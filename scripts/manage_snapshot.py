#!/usr/bin/env python3
"""Save, list, diff, and restore chapter snapshots under history/chXXX/.

Always backs up the current live chapter before restoring an older snapshot so
no pre-rollback version is ever lost, and invalidates stale sign-off state when
a chapter is restored.
"""

from __future__ import annotations

import argparse
import difflib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_archive import FIVE_ARCHIVE_KEYS, atomic_write_json, load_or_init_state, sha256_file, state_path  # noqa: E402


def history_dir(project: Path, chapter: int) -> Path:
    return project / "history" / f"ch{chapter:03d}"


def save_snapshot(project: Path, chapter: int, label: str, source: Path | None = None) -> Path:
    src = source if source is not None else (project / f"chapters/ch{chapter:03d}.md")
    if not src.is_file():
        raise FileNotFoundError(f"Source file not found: {src}")
    hdir = history_dir(project, chapter)
    hdir.mkdir(parents=True, exist_ok=True)
    fname = label if label.endswith(".md") else f"{label}.md"
    dst = hdir / fname
    shutil.copy2(src, dst)
    return dst


def restore_snapshot(project: Path, chapter: int, label: str) -> dict:
    hdir = history_dir(project, chapter)
    fname = label if label.endswith(".md") else f"{label}.md"
    snap = hdir / fname
    if not snap.is_file():
        raise FileNotFoundError(f"Snapshot not found: {snap}")

    live = project / f"chapters/ch{chapter:03d}.md"
    live.parent.mkdir(parents=True, exist_ok=True)

    backup_rel = None
    if live.is_file():
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_name = f"pre-restore-{ts}.md"
        backup_path = hdir / backup_name
        shutil.copy2(live, backup_path)
        backup_rel = backup_path.relative_to(project).as_posix()

    shutil.copy2(snap, live)

    # Invalidate prior sign-off & mark downstream archives pending re-verification
    st = load_or_init_state(project, chapter)
    st["draft_revision"] = int(st.get("draft_revision", 0)) + 1
    st["draft_sha256"] = sha256_file(live)
    st["approved_revision"] = None
    st["approved_sha256"] = None
    st["archive_done"] = []
    st["archive_pending"] = list(FIVE_ARCHIVE_KEYS)
    st["stage"] = "final_signoff"
    atomic_write_json(state_path(project, chapter), st)

    return {
        "restored_from": snap.relative_to(project).as_posix(),
        "live_file": live.relative_to(project).as_posix(),
        "pre_restore_backup": backup_rel,
        "new_draft_revision": st["draft_revision"],
        "signoff_invalidated": True,
    }


def diff_snapshots(project: Path, chapter: int, from_label: str, to_label: str) -> str:
    hdir = history_dir(project, chapter)
    f1 = hdir / (from_label if from_label.endswith(".md") else f"{from_label}.md")
    f2 = (
        project / f"chapters/ch{chapter:03d}.md"
        if to_label == "live"
        else hdir / (to_label if to_label.endswith(".md") else f"{to_label}.md")
    )
    lines1 = f1.read_text(encoding="utf-8").splitlines(keepends=True)
    lines2 = f2.read_text(encoding="utf-8").splitlines(keepends=True)
    return "".join(difflib.unified_diff(lines1, lines2, fromfile=f1.name, tofile=f2.name))


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage chapter snapshots under history/chXXX/.")
    parser.add_argument("--project", required=True)
    parser.add_argument("--chapter", type=int, required=True)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_save = sub.add_parser("save", help="Save a snapshot (e.g. draft-v1, review, decisions, final-v2)")
    p_save.add_argument("--label", required=True)
    p_save.add_argument("--source", default=None, help="Optional source file path")

    sub.add_parser("list", help="List saved snapshots")

    p_diff = sub.add_parser("diff", help="Diff two snapshots (or snapshot vs live)")
    p_diff.add_argument("--from-label", required=True)
    p_diff.add_argument("--to-label", default="live")

    p_res = sub.add_parser("restore", help="Restore a snapshot (auto-backs up current live file)")
    p_res.add_argument("--label", required=True)

    args = parser.parse_args()
    project = Path(args.project).resolve()

    if args.cmd == "save":
        src = Path(args.source).resolve() if args.source else None
        dst = save_snapshot(project, args.chapter, args.label, src)
        print(json.dumps({"saved": dst.relative_to(project).as_posix()}, ensure_ascii=False))
        return 0

    if args.cmd == "list":
        hdir = history_dir(project, args.chapter)
        items = sorted(p.name for p in hdir.glob("*.md")) if hdir.is_dir() else []
        print(json.dumps({"chapter": args.chapter, "snapshots": items}, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "diff":
        print(diff_snapshots(project, args.chapter, args.from_label, args.to_label))
        return 0

    if args.cmd == "restore":
        res = restore_snapshot(project, args.chapter, args.label)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
