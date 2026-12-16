#!/usr/bin/env python3
"""Manage authoritative per-chapter state (state/chXXX.json) and verify the 5
archives against the currently signed-off chapter prose (SHA-256 verified).

Supports atomic writes, external-edit detection (invalidating stale outline
confirmations or stale prose sign-offs), crash-resume detection, and idempotent
archive recording.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

FIVE_ARCHIVE_KEYS = [
    "chapter_summaries",
    "timeline",
    "foreshadowing",
    "worldbook",
    "characters",
]


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def state_path(project: Path, chapter: int) -> Path:
    return project / "state" / f"ch{chapter:03d}.json"


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".json.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def load_or_init_state(project: Path, chapter: int) -> dict[str, Any]:
    sp = state_path(project, chapter)
    if sp.is_file():
        return json.loads(sp.read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "chapter": chapter,
        "stage": "brief",
        "outline_revision": 0,
        "outline_sha256": None,
        "author_confirmed_revision": None,
        "draft_revision": 0,
        "draft_sha256": None,
        "approved_revision": None,
        "approved_sha256": None,
        "review_status": "pending",
        "archive_done": [],
        "archive_pending": list(FIVE_ARCHIVE_KEYS),
        "archive_records": {},
    }


def reconcile_external_edits(project: Path, st: dict[str, Any]) -> list[str]:
    """Detect out-of-band edits to outline or chapter prose and invalidate stale approvals."""
    chapter = int(st["chapter"])
    notices: list[str] = []

    outline_p = project / f"outline/chapter_outlines/ch{chapter:03d}.md"
    live_outline_hash = sha256_file(outline_p)
    if (
        live_outline_hash is not None
        and st.get("outline_sha256") is not None
        and live_outline_hash != st["outline_sha256"]
    ):
        st["outline_sha256"] = live_outline_hash
        st["outline_revision"] = int(st.get("outline_revision", 0)) + 1
        st["author_confirmed_revision"] = None
        if st.get("stage") in {"drafting", "structural_review", "review", "final_signoff", "archiving", "done"}:
            st["stage"] = "awaiting_outline_confirmation"
        notices.append("Outline changed externally: author confirmation invalidated.")

    draft_p = project / f"chapters/ch{chapter:03d}.md"
    live_draft_hash = sha256_file(draft_p)
    if (
        live_draft_hash is not None
        and st.get("approved_sha256") is not None
        and live_draft_hash != st["approved_sha256"]
    ):
        st["draft_sha256"] = live_draft_hash
        st["draft_revision"] = int(st.get("draft_revision", 0)) + 1
        st["approved_revision"] = None
        st["approved_sha256"] = None
        st["stage"] = "final_signoff"
        # All previous archive records are now stale relative to the new prose
        st["archive_done"] = []
        st["archive_pending"] = list(FIVE_ARCHIVE_KEYS)
        notices.append("Chapter prose changed after sign-off: prior sign-off and archive status invalidated.")

    return notices


def check_archive(project: Path, chapter: int) -> dict[str, Any]:
    st = load_or_init_state(project, chapter)
    notices = reconcile_external_edits(project, st)
    if notices:
        atomic_write_json(state_path(project, chapter), st)

    issues: list[str] = list(notices)
    draft_p = project / f"chapters/ch{chapter:03d}.md"
    live_hash = sha256_file(draft_p)

    if st.get("approved_revision") is None or st.get("approved_sha256") is None:
        issues.append("Chapter has no valid final sign-off (Stage 6 required before archiving).")
    elif live_hash != st.get("approved_sha256"):
        issues.append("Live chapter prose differs from approved_sha256; re-sign-off required.")

    pending: list[str] = []
    stale: list[str] = []
    done: list[str] = []
    records = st.get("archive_records", {})
    for key in FIVE_ARCHIVE_KEYS:
        rec = records.get(key)
        if not rec:
            pending.append(key)
        elif (
            st.get("approved_revision") is None
            or rec.get("draft_revision") != st.get("approved_revision")
            or rec.get("draft_sha256") != st.get("approved_sha256")
        ):
            stale.append(key)
            pending.append(key)
        else:
            done.append(key)

    if pending:
        issues.append(f"Pending archives: {', '.join(pending)}")
    if stale:
        issues.append(f"Stale archives (outdated revision/hash): {', '.join(stale)}")

    # Next resumable action
    if st.get("author_confirmed_revision") != st.get("outline_revision") or st.get("outline_revision", 0) == 0:
        resume_action = "await_author_outline_confirmation"
    elif st.get("approved_revision") is None:
        resume_action = "run_stage_6_final_signoff"
    elif pending:
        resume_action = f"complete_pending_archives:{','.join(pending)}"
    else:
        resume_action = "completed"

    return {
        "ok": len(issues) == 0,
        "chapter": chapter,
        "stage": st.get("stage"),
        "outline_revision": st.get("outline_revision"),
        "author_confirmed_revision": st.get("author_confirmed_revision"),
        "draft_revision": st.get("draft_revision"),
        "approved_revision": st.get("approved_revision"),
        "archive_done": done,
        "archive_pending": pending,
        "archive_stale": stale,
        "resume_action": resume_action,
        "issues": issues,
    }


def record_archive_done(
    project: Path, chapter: int, archive_key: str, note: str = ""
) -> dict[str, Any]:
    if archive_key not in FIVE_ARCHIVE_KEYS:
        raise ValueError(f"Unknown archive key: {archive_key}")
    st = load_or_init_state(project, chapter)
    notices = reconcile_external_edits(project, st)
    if notices or st.get("approved_revision") is None or st.get("approved_sha256") is None:
        atomic_write_json(state_path(project, chapter), st)
        raise RuntimeError(
            "Cannot mark archive done without a valid, up-to-date Stage 6 sign-off."
        )

    records = st.setdefault("archive_records", {})
    existing = records.get(archive_key)
    already_recorded = (
        existing is not None
        and existing.get("draft_revision") == st["approved_revision"]
        and existing.get("draft_sha256") == st["approved_sha256"]
    )
    if not already_recorded:
        records[archive_key] = {
            "draft_revision": st["approved_revision"],
            "draft_sha256": st["approved_sha256"],
            "note": note,
        }

    done = [
        k
        for k in FIVE_ARCHIVE_KEYS
        if k in records
        and records[k].get("draft_revision") == st["approved_revision"]
        and records[k].get("draft_sha256") == st["approved_sha256"]
    ]
    pending = [k for k in FIVE_ARCHIVE_KEYS if k not in done]
    st["archive_done"] = done
    st["archive_pending"] = pending
    st["stage"] = "done" if not pending else "archiving"
    atomic_write_json(state_path(project, chapter), st)
    return {
        "archive": archive_key,
        "idempotent_noop": already_recorded,
        "archive_done": done,
        "archive_pending": pending,
        "stage": st["stage"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Check or update chapter state and 5-archive status.")
    parser.add_argument("--project", required=True)
    parser.add_argument("--chapter", type=int, required=True)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="Check state and 5-archive completeness")

    p_out = sub.add_parser("set-outline", help="Record new outline revision (clears confirmation)")
    p_out.add_argument("--confirm", action="store_true", help="Also mark author confirmed")

    sub.add_parser("confirm-outline", help="Mark current outline revision as confirmed by author")

    p_dr = sub.add_parser("set-draft", help="Record new draft revision (invalidates prior sign-off)")
    p_dr.add_argument("--stage", default="drafting")

    sub.add_parser("sign-off", help="Sign off current chapter prose (Stage 6 Gate 5)")

    p_ar = sub.add_parser("mark-archive", help="Idempotently record one of the 5 archives as done")
    p_ar.add_argument("--archive", required=True, choices=FIVE_ARCHIVE_KEYS)
    p_ar.add_argument("--note", default="")

    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    project = Path(args.project).resolve()
    sp = state_path(project, args.chapter)

    if args.cmd == "check":
        res = check_archive(project, args.chapter)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    st = load_or_init_state(project, args.chapter)
    if args.cmd == "set-outline":
        out_p = project / f"outline/chapter_outlines/ch{args.chapter:03d}.md"
        st["outline_revision"] = int(st.get("outline_revision", 0)) + 1
        st["outline_sha256"] = sha256_file(out_p)
        st["author_confirmed_revision"] = st["outline_revision"] if args.confirm else None
        st["stage"] = "drafting" if args.confirm else "awaiting_outline_confirmation"
        atomic_write_json(sp, st)
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "confirm-outline":
        out_p = project / f"outline/chapter_outlines/ch{args.chapter:03d}.md"
        live = sha256_file(out_p)
        if live is None:
            print("ERROR: outline file does not exist", file=sys.stderr)
            return 1
        if st.get("outline_revision", 0) == 0 or live != st.get("outline_sha256"):
            st["outline_revision"] = int(st.get("outline_revision", 0)) + 1
            st["outline_sha256"] = live
        st["author_confirmed_revision"] = st["outline_revision"]
        st["stage"] = "drafting"
        atomic_write_json(sp, st)
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "set-draft":
        dr_p = project / f"chapters/ch{args.chapter:03d}.md"
        st["draft_revision"] = int(st.get("draft_revision", 0)) + 1
        st["draft_sha256"] = sha256_file(dr_p)
        st["approved_revision"] = None
        st["approved_sha256"] = None
        st["archive_done"] = []
        st["archive_pending"] = list(FIVE_ARCHIVE_KEYS)
        st["stage"] = args.stage
        atomic_write_json(sp, st)
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "sign-off":
        dr_p = project / f"chapters/ch{args.chapter:03d}.md"
        live = sha256_file(dr_p)
        if live is None:
            print("ERROR: chapter prose file does not exist", file=sys.stderr)
            return 1
        if st.get("draft_revision", 0) == 0 or live != st.get("draft_sha256"):
            st["draft_revision"] = int(st.get("draft_revision", 0)) + 1
            st["draft_sha256"] = live
        st["approved_revision"] = st["draft_revision"]
        st["approved_sha256"] = live
        st["stage"] = "archiving"
        atomic_write_json(sp, st)
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "mark-archive":
        res = record_archive_done(project, args.chapter, args.archive, args.note)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
