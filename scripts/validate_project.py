#!/usr/bin/env python3
"""Validate Novel Studio project structure, chapter numbering, worldbook index,
UTF-8 size threshold, and presence of the 5 core archives.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

WORLDBOOK_SPLIT_BYTES = 15360  # 15 KB UTF-8
FIVE_ARCHIVES = [
    "codex/chapter_summaries.md",
    "codex/timeline.md",
    "codex/foreshadowing.md",
    "codex/worldbook.md",
    "codex/characters.md",
]


def validate_project(project: Path) -> dict:
    errors: list[str] = []
    warnings: list[str] = []

    if not project.is_dir():
        return {"ok": False, "errors": [f"Project directory not found: {project}"], "warnings": []}

    # 1. Required directories & files
    for req_dir in ("outline", "chapters", "codex"):
        if not (project / req_dir).is_dir():
            errors.append(f"Missing required directory: {req_dir}/")

    if not (project / "NOVEL_STATUS.md").is_file():
        warnings.append("Missing NOVEL_STATUS.md")

    # 2. Five archives check
    missing_archives = [rel for rel in FIVE_ARCHIVES if not (project / rel).is_file()]
    for rel in missing_archives:
        errors.append(f"Missing core archive: {rel}")

    # 3. Chapter numbering check
    ch_dir = project / "chapters"
    chapter_nums: list[int] = []
    if ch_dir.is_dir():
        for p in sorted(ch_dir.glob("*.md")):
            m = re.match(r"^ch(\d{3,})\.md$", p.name)
            if not m:
                warnings.append(f"Non-standard chapter filename: chapters/{p.name}")
            else:
                chapter_nums.append(int(m.group(1)))
        if len(chapter_nums) != len(set(chapter_nums)):
            errors.append("Duplicate chapter numbers detected in chapters/")

    # 4. Worldbook size & index validation
    wb_path = project / "codex/worldbook.md"
    wb_bytes = 0
    wb_entries = 0
    if wb_path.is_file():
        wb_raw = wb_path.read_bytes()
        wb_bytes = len(wb_raw)
        if wb_bytes > WORLDBOOK_SPLIT_BYTES:
            warnings.append(
                f"codex/worldbook.md is {wb_bytes} UTF-8 bytes (> {WORLDBOOK_SPLIT_BYTES}); consider splitting by category."
            )
        seen_ids: set[str] = set()
        for line in wb_raw.decode("utf-8").splitlines():
            s = line.strip()
            if not s.startswith("|") or s.startswith("| :---") or "词条ID" in s:
                continue
            cols = [c.strip() for c in s.strip("|").split("|")]
            if len(cols) >= 6 and re.match(r"^WB-\d+$", cols[0]):
                wb_entries += 1
                eid = cols[0]
                if eid in seen_ids:
                    errors.append(f"Duplicate worldbook ID: {eid}")
                seen_ids.add(eid)
                rel_file = cols[5].strip("`") if len(cols) >= 7 else "codex/worldbook.md"
                target = project / rel_file
                if not target.is_file():
                    errors.append(f"Broken worldbook index link: {eid} -> {rel_file}")
                else:
                    if f"[{eid}]" not in target.read_text(encoding="utf-8"):
                        errors.append(f"Worldbook entry [{eid}] not found inside {rel_file}")

    return {
        "ok": len(errors) == 0,
        "project": str(project),
        "chapters_found": len(chapter_nums),
        "worldbook_utf8_bytes": wb_bytes,
        "worldbook_entries": wb_entries,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a Novel Studio project.")
    parser.add_argument("--project", required=True, help="Path to novel project directory")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    res = validate_project(Path(args.project).resolve())
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        status = "OK" if res["ok"] else "FAILED"
        print(
            f"[validate_project] {status} | chapters={res['chapters_found']} | "
            f"worldbook={res['worldbook_utf8_bytes']}B ({res['worldbook_entries']} entries)"
        )
        for e in res["errors"]:
            print(f"  ERROR: {e}")
        for w in res["warnings"]:
            print(f"  WARN:  {w}")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
