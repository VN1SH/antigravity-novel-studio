#!/usr/bin/env python3
"""Track foreshadowing (Fxxx) and hidden subplots (Sxxx) in codex/foreshadowing.md.

Allocates next unique F/S IDs, validates statuses, and produces active payoff
reminders while strictly excluding [已回收] and [已废弃] entries.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CLOSED_STATUSES = ("[已回收]", "[已废弃]")


def parse_foreshadowing(project: Path) -> list[dict]:
    path = project / "codex/foreshadowing.md"
    if not path.is_file():
        return []
    items: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s.startswith("|") or s.startswith("| :---") or "| 编号 |" in s:
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) >= 5 and re.match(r"^[FS]\d+$", cols[0]):
            item_id = cols[0]
            kind = "subplot" if item_id.startswith("S") else "foreshadowing"
            status_col = cols[5] if kind == "subplot" and len(cols) >= 6 else cols[4]
            closed = any(tag in status_col for tag in CLOSED_STATUSES)
            items.append(
                {
                    "id": item_id,
                    "kind": kind,
                    "title": cols[1],
                    "status": status_col.strip("`"),
                    "closed": closed,
                    "raw_cols": cols,
                }
            )
    return items


def next_id(items: list[dict], prefix: str) -> str:
    nums = [
        int(it["id"][1:])
        for it in items
        if it["id"].startswith(prefix) and it["id"][1:].isdigit()
    ]
    nxt = (max(nums) + 1) if nums else 1
    return f"{prefix}{nxt:03d}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Track Fxxx/Sxxx foreshadowing and subplots.")
    parser.add_argument("--project", required=True)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_next = sub.add_parser("next-id", help="Allocate next Fxxx or Sxxx ID")
    p_next.add_argument("--prefix", choices=["F", "S"], default="F")

    sub.add_parser("report", help="Report open foreshadowing/subplots (excludes closed/abandoned)")
    args = parser.parse_args()

    project = Path(args.project).resolve()
    items = parse_foreshadowing(project)

    if args.cmd == "next-id":
        print(json.dumps({"next_id": next_id(items, args.prefix)}, ensure_ascii=False))
        return 0

    if args.cmd == "report":
        active = [it for it in items if not it["closed"]]
        closed = [it for it in items if it["closed"]]
        print(
            json.dumps(
                {
                    "total": len(items),
                    "active_count": len(active),
                    "closed_excluded_count": len(closed),
                    "active_reminders": [
                        {"id": it["id"], "kind": it["kind"], "title": it["title"], "status": it["status"]}
                        for it in active
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
