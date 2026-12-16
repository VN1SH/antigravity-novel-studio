#!/usr/bin/env python3
"""Style sample selector, verbatim author-line protector, and candidate-rule guard.

Subcommands:
  check-verbatim    Verify all [逐字保留] lines from an anchor/rough-draft file
                    remain verbatim in the target chapter (only checks [逐字保留],
                    leaving [保留语气] and [可自由扩写] flexible).
  check-candidates  Verify no [待确认] or [已拒绝] candidate preferences from
                    codex/style_candidates.md leaked into codex/style_guide.md.
  select-samples    Select a small number of scene-matched style samples from
                    codex/style_samples/index.md.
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


def parse_protected_lines(anchor_text: str) -> dict[str, list[str]]:
    buckets: dict[str, list[str]] = {
        "verbatim": [],
        "tone": [],
        "free": [],
    }
    for raw in anchor_text.splitlines():
        line = raw.strip().lstrip("-* ").strip()
        if line.startswith("[逐字保留]"):
            phrase = line[len("[逐字保留]") :].strip(" ：:")
            if phrase:
                buckets["verbatim"].append(phrase)
        elif line.startswith("[保留语气]"):
            phrase = line[len("[保留语气]") :].strip(" ：:")
            if phrase:
                buckets["tone"].append(phrase)
        elif line.startswith("[可自由扩写]"):
            phrase = line[len("[可自由扩写]") :].strip(" ：:")
            if phrase:
                buckets["free"].append(phrase)
    return buckets


def check_verbatim(anchors_path: Path, chapter_path: Path) -> dict[str, Any]:
    buckets = parse_protected_lines(read_text(anchors_path))
    chapter_text = read_text(chapter_path)
    missing: list[str] = []
    preserved: list[str] = []

    for phrase in buckets["verbatim"]:
        if phrase in chapter_text:
            preserved.append(phrase)
        else:
            missing.append(phrase)

    return {
        "ok": len(missing) == 0,
        "verbatim_checked": len(buckets["verbatim"]),
        "verbatim_preserved": preserved,
        "verbatim_missing": missing,
        "tone_advisory_count": len(buckets["tone"]),
        "free_expand_count": len(buckets["free"]),
    }


def check_candidates(candidates_path: Path, style_guide_path: Path) -> dict[str, Any]:
    cand_text = read_text(candidates_path)
    guide_text = read_text(style_guide_path)
    leaked: list[dict[str, str]] = []
    pending_count = 0

    for raw in cand_text.splitlines():
        s = raw.strip()
        if not s.startswith("|") or s.startswith("| :---") or "候选 ID" in s or "候选ID" in s:
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) >= 4 and re.match(r"^SC\d+$", cols[0]):
            cid, rule_text, status = cols[0], cols[1], cols[3]
            if "[待确认]" in status or "[已拒绝]" in status:
                pending_count += 1
                if rule_text and rule_text in guide_text:
                    leaked.append({"id": cid, "rule": rule_text, "status": status})

    return {
        "ok": len(leaked) == 0,
        "unconfirmed_or_rejected_checked": pending_count,
        "leaked_into_style_guide": leaked,
    }


def select_samples(project: Path, scene: str, limit: int = 2) -> dict[str, Any]:
    idx_path = project / "codex/style_samples/index.md"
    text = read_text(idx_path)
    matches: list[dict[str, str]] = []

    for raw in text.splitlines():
        s = raw.strip()
        if not s.startswith("|") or s.startswith("| :---") or "样本 ID" in s or "样本ID" in s:
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) >= 5 and re.match(r"^SS\d+$", cols[0]):
            sid, tags, rel_file, source_ver, note = (
                cols[0],
                cols[1],
                cols[2].strip("`"),
                cols[3],
                cols[4],
            )
            if scene in tags:
                sample_path = project / rel_file
                matches.append(
                    {
                        "id": sid,
                        "scene_tags": tags,
                        "file": rel_file,
                        "source_version": source_ver,
                        "note": note,
                        "exists": sample_path.is_file(),
                        "excerpt": read_text(sample_path)[:400] if sample_path.is_file() else "",
                    }
                )
            if len(matches) >= limit:
                break

    return {
        "project": str(project),
        "scene": scene,
        "matched_count": len(matches),
        "samples": matches,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Style sample selection & author-line protection checks.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_v = sub.add_parser("check-verbatim")
    p_v.add_argument("--anchors", required=True)
    p_v.add_argument("--chapter", required=True)

    p_c = sub.add_parser("check-candidates")
    p_c.add_argument("--candidates", required=True)
    p_c.add_argument("--style-guide", required=True)

    p_s = sub.add_parser("select-samples")
    p_s.add_argument("--project", required=True)
    p_s.add_argument("--scene", required=True)
    p_s.add_argument("--limit", type=int, default=2)

    args = parser.parse_args()
    if args.cmd == "check-verbatim":
        res = check_verbatim(Path(args.anchors).resolve(), Path(args.chapter).resolve())
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    if args.cmd == "check-candidates":
        res = check_candidates(Path(args.candidates).resolve(), Path(args.style_guide).resolve())
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    if args.cmd == "select-samples":
        res = select_samples(Path(args.project).resolve(), args.scene, args.limit)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
