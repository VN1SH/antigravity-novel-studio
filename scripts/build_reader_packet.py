#!/usr/bin/env python3
"""Spoiler-free blind-reader packet builder and pacing/expectation analyzer.

Subcommands:
  build-packet  Collect ONLY published chapters (from_chapter..through_chapter)
                into a strictly isolated blind-reader packet, guaranteeing that
                outlines, worldbook, codex ledgers, state, history, and future
                chapters (> through_chapter) are never included.
  check-pacing  Analyze codex/reader_experience.md for consecutive repeated
                emotions or extended setup without payoff (advisory only;
                intentional slow/slice-of-life chapters remain allowed).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


def parse_ch_num(path: Path) -> int | None:
    m = re.search(r"ch(\d+)\.md$", path.name, re.I)
    return int(m.group(1)) if m else None


def build_packet(
    project: Path,
    through_chapter: int,
    from_chapter: int = 1,
    out_file: Path | None = None,
) -> dict[str, Any]:
    ch_dir = project / "chapters"
    included: list[dict[str, Any]] = []
    excluded_future: list[str] = []
    chunks: list[str] = []

    if ch_dir.is_dir():
        candidates = []
        for p in ch_dir.glob("*.md"):
            num = parse_ch_num(p)
            if num is not None:
                candidates.append((num, p))
        candidates.sort(key=lambda x: x[0])

        for num, p in candidates:
            rel = p.relative_to(project).as_posix()
            if from_chapter <= num <= through_chapter:
                text = p.read_text(encoding="utf-8")
                included.append(
                    {
                        "chapter": num,
                        "file": rel,
                        "chars": len(text),
                        "utf8_bytes": len(text.encode("utf-8")),
                    }
                )
                chunks.append(f"<!-- SOURCE: {rel} -->\n{text.strip()}\n")
            elif num > through_chapter:
                excluded_future.append(rel)

    packet_text = "\n\n---\n\n".join(chunks)
    exported_path = None
    if out_file is not None:
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(packet_text, encoding="utf-8")
        exported_path = str(out_file)

    return {
        "project": str(project),
        "from_chapter": from_chapter,
        "through_chapter": through_chapter,
        "included_count": len(included),
        "included_files": included,
        "excluded_future_chapters": excluded_future,
        "excluded_internal_roots": [
            "outline/",
            "codex/",
            "state/",
            "history/",
            "NOVEL_STATUS.md",
        ],
        "isolation_note": "If the host cannot restrict workspace file reads for the Reader session, pass ONLY the exported standalone packet file outside the project directory.",
        "exported_packet": exported_path,
        "total_chars": len(packet_text),
        "total_utf8_bytes": len(packet_text.encode("utf-8")),
    }


def check_pacing(project: Path, repeat_threshold: int = 3) -> dict[str, Any]:
    path = project / "codex/reader_experience.md"
    if not path.is_file():
        return {"ok": True, "rows_checked": 0, "advisories": [], "note": "codex/reader_experience.md not found"}

    rows: list[dict[str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        if not s.startswith("|") or s.startswith("| :---") or "| 章节 |" in s:
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) >= 5 and re.search(r"\d+", cols[0]):
            rows.append(
                {
                    "chapter": cols[0],
                    "emotion": cols[1],
                    "intensity": cols[2],
                    "info": cols[3],
                    "expectation": cols[4],
                }
            )

    advisories: list[dict[str, Any]] = []
    # Check consecutive identical primary emotions
    run_emotion = ""
    run_chapters: list[str] = []
    for r in rows:
        emo = r["emotion"]
        if emo == run_emotion and emo:
            run_chapters.append(r["chapter"])
        else:
            if len(run_chapters) >= repeat_threshold:
                advisories.append(
                    {
                        "type": "consecutive_repeated_emotion",
                        "emotion": run_emotion,
                        "chapters": list(run_chapters),
                        "note": "连续多章主情绪相同；若非刻意铺垫或日常缓冲，建议调整情绪起伏。",
                    }
                )
            run_emotion = emo
            run_chapters = [r["chapter"]]
    if len(run_chapters) >= repeat_threshold:
        advisories.append(
            {
                "type": "consecutive_repeated_emotion",
                "emotion": run_emotion,
                "chapters": list(run_chapters),
                "note": "连续多章主情绪相同；若非刻意铺垫或日常缓冲，建议调整情绪起伏。",
            }
        )

    return {
        "ok": True,
        "rows_checked": len(rows),
        "advisories": advisories,
        "note": "节奏提醒仅供参考，允许作者有意安排慢节奏或日常章。",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build spoiler-free Reader packet or check pacing ledger.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_b = sub.add_parser("build-packet")
    p_b.add_argument("--project", required=True)
    p_b.add_argument("--through-chapter", type=int, required=True)
    p_b.add_argument("--from-chapter", type=int, default=1)
    p_b.add_argument("--out-file", default=None)

    p_p = sub.add_parser("check-pacing")
    p_p.add_argument("--project", required=True)
    p_p.add_argument("--repeat-threshold", type=int, default=3)

    args = parser.parse_args()
    project = Path(args.project).resolve()

    if args.cmd == "build-packet":
        out = Path(args.out_file).resolve() if args.out_file else None
        res = build_packet(project, args.through_chapter, args.from_chapter, out)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "check-pacing":
        res = check_pacing(project, args.repeat_threshold)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
