#!/usr/bin/env python3
"""Character knowledge matrix point-in-time replay & historical rewrite impact tracker.

Subcommands:
  snapshot  Replay codex/knowledge_matrix.md event log up to a target chapter
            (and optional scene) so auditing Chapter 33 after Chapter 40 still
            uses each character's exact knowledge at Chapter 33.
  impact    Given a modified archived chapter and changed fact/entity keywords
            or IDs (Kxxx / WB-xxx / Fxxx), locate all affected codex entries and
            downstream chapters (> N), separating direct citations from items
            needing verification, while leaving unrelated chapters untouched.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def parse_chapter_int(val: str) -> int:
    m = re.search(r"\d+", val)
    return int(m.group(0)) if m else 0


def parse_knowledge_matrix(project: Path) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Parse base facts and append-only cognition event log from codex/knowledge_matrix.md."""
    path = project / "codex/knowledge_matrix.md"
    text = read_text(path)
    if not text:
        return {}, []

    facts: dict[str, dict[str, Any]] = {}
    events: list[dict[str, Any]] = []
    section = ""

    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("##"):
            if "历史" in line or "变更日志" in line:
                section = "log"
            elif "快照" in line or "矩阵" in line or "事实" in line:
                section = "facts"
            continue
        if not line.startswith("|") or line.startswith("| :---") or "| 事实 ID |" in line or "| 事实ID |" in line:
            continue

        cols = [c.strip() for c in line.strip("|").split("|")]
        if section == "log" and len(cols) >= 9 and re.match(r"^K\d+$", cols[0]):
            events.append(
                {
                    "fact_id": cols[0],
                    "chapter": parse_chapter_int(cols[1]),
                    "scene": cols[2],
                    "subject": cols[3],
                    "state": cols[4],
                    "method": cols[5],
                    "source": cols[6],
                    "confidence": cols[7],
                    "disclosure_scope": cols[8],
                    "evidence": cols[9] if len(cols) > 9 else "",
                }
            )
        elif section != "log" and len(cols) >= 3 and re.match(r"^K\d+$", cols[0]):
            facts[cols[0]] = {
                "fact_id": cols[0],
                "objective_truth": cols[1],
                "basis": cols[-1],
            }

    return facts, events


def build_snapshot(
    project: Path,
    as_of_chapter: int,
    as_of_scene: str | None = None,
    character: str | None = None,
) -> dict[str, Any]:
    """Replay cognition events up to as_of_chapter (inclusive) to reconstruct state."""
    facts, events = parse_knowledge_matrix(project)
    # Sort chronologically by chapter (preserving log order within same chapter)
    indexed_events = list(enumerate(events))
    indexed_events.sort(key=lambda pair: (pair[1]["chapter"], pair[0]))

    state_by_fact: dict[str, dict[str, Any]] = {}
    for fid, fmeta in facts.items():
        state_by_fact[fid] = {
            "fact_id": fid,
            "objective_truth": fmeta["objective_truth"],
            "subjects": {},
        }

    for _, ev in indexed_events:
        if ev["chapter"] > as_of_chapter:
            continue
        if as_of_scene and ev["chapter"] == as_of_chapter and ev["scene"] > as_of_scene:
            continue
        fid = ev["fact_id"]
        if fid not in state_by_fact:
            state_by_fact[fid] = {
                "fact_id": fid,
                "objective_truth": "",
                "subjects": {},
            }
        subj = ev["subject"]
        if character and subj != character:
            continue
        state_by_fact[fid]["subjects"][subj] = {
            "state": ev["state"],
            "learned_chapter": ev["chapter"],
            "scene": ev["scene"],
            "method": ev["method"],
            "source": ev["source"],
            "confidence": ev["confidence"],
            "disclosure_scope": ev["disclosure_scope"],
            "evidence": ev["evidence"],
        }

    return {
        "project": str(project),
        "as_of_chapter": as_of_chapter,
        "as_of_scene": as_of_scene,
        "character_filter": character,
        "facts": list(state_by_fact.values()),
    }


def expand_worldbook_aliases(project: Path, terms: set[str]) -> set[str]:
    """Expand WB-xxx IDs or terms using codex/worldbook.md index aliases."""
    wb_path = project / "codex/worldbook.md"
    text = read_text(wb_path)
    if not text:
        return terms
    expanded = set(terms)
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("|") or line.startswith("| :---") or "词条ID" in line:
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) >= 6 and re.match(r"^WB-\d+$", cols[0]):
            entry_terms = {cols[0], cols[1]}
            for kw in re.split(r"[,，、;/|]+", cols[3].replace("`", "")):
                if kw.strip():
                    entry_terms.add(kw.strip())
            if expanded & entry_terms:
                expanded.update(entry_terms)
    return {t for t in expanded if len(t) >= 2}


def analyze_impact(
    project: Path,
    changed_chapter: int,
    keywords: list[str],
    ids: list[str],
) -> dict[str, Any]:
    """Scan codex files and downstream chapters (> changed_chapter) for impact."""
    raw_terms = {k.strip() for k in keywords + ids if k.strip()}
    search_terms = sorted(expand_worldbook_aliases(project, raw_terms), key=len, reverse=True)

    direct_chapter_impacts: list[dict[str, Any]] = []
    review_chapter_suspects: list[dict[str, Any]] = []
    unaffected_chapters: list[str] = []

    ch_dir = project / "chapters"
    if ch_dir.is_dir():
        for p in sorted(ch_dir.glob("*.md")):
            m = re.search(r"ch(\d+)\.md$", p.name, re.I)
            if not m:
                continue
            num = int(m.group(1))
            if num <= changed_chapter:
                continue
            rel = p.relative_to(project).as_posix()
            hits: list[dict[str, Any]] = []
            for idx, ln in enumerate(read_text(p).splitlines(), start=1):
                matched = [t for t in search_terms if t in ln]
                if matched:
                    hits.append({"line": idx, "matched": matched, "excerpt": ln.strip()})
            if hits:
                # Direct item/ID/exact keyword hits are marked high-confidence conflicts/references
                has_exact_id_or_kw = any(
                    any(t in raw_terms for t in h["matched"]) for h in hits
                )
                entry = {
                    "chapter": num,
                    "file": rel,
                    "status": "[待复核]",
                    "confidence": "明确直接引用" if has_exact_id_or_kw else "待核实推测",
                    "hits": hits,
                }
                if has_exact_id_or_kw:
                    direct_chapter_impacts.append(entry)
                else:
                    review_chapter_suspects.append(entry)
            else:
                unaffected_chapters.append(rel)

    affected_codex: list[dict[str, Any]] = []
    codex_dir = project / "codex"
    if codex_dir.is_dir():
        for p in sorted(codex_dir.rglob("*.md")):
            rel = p.relative_to(project).as_posix()
            hits = []
            for idx, ln in enumerate(read_text(p).splitlines(), start=1):
                matched = [t for t in search_terms if t in ln]
                if matched or f"第 {changed_chapter} 章" in ln or f"第{changed_chapter}章" in ln:
                    hits.append(
                        {
                            "line": idx,
                            "matched": matched or [f"第 {changed_chapter} 章"],
                            "excerpt": ln.strip(),
                        }
                    )
            if hits:
                affected_codex.append(
                    {"file": rel, "status": "[待复核]", "hit_count": len(hits), "hits": hits[:10]}
                )

    return {
        "project": str(project),
        "changed_chapter": changed_chapter,
        "expanded_terms": search_terms,
        "direct_chapter_impacts": direct_chapter_impacts,
        "review_chapter_suspects": review_chapter_suspects,
        "unaffected_chapters": unaffected_chapters,
        "affected_codex": affected_codex,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Replay character knowledge matrix or trace historical rewrite impact."
    )
    parser.add_argument("--project", required=True)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_snap = sub.add_parser("snapshot", help="Reconstruct knowledge state as of a target chapter/scene")
    p_snap.add_argument("--chapter", type=int, required=True)
    p_snap.add_argument("--scene", default=None)
    p_snap.add_argument("--character", default=None)

    p_imp = sub.add_parser("impact", help="Trace downstream chapters & codex impacted by editing an old chapter")
    p_imp.add_argument("--chapter", type=int, required=True)
    p_imp.add_argument("--keyword", action="append", default=[])
    p_imp.add_argument("--id", dest="ids", action="append", default=[])

    args = parser.parse_args()
    project = Path(args.project).resolve()

    if args.cmd == "snapshot":
        res = build_snapshot(project, args.chapter, args.scene, args.character)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "impact":
        res = analyze_impact(project, args.chapter, args.keyword, args.ids)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
