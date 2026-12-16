"""Acceptance verification for Novel Studio v1.3.0:
- Crash recovery across 3 interruption points (awaiting confirmation, revising, 3/5 archived)
- Idempotent archiving (re-running leaves counts & contents unchanged)
- External edit detection invalidating stale confirmations & sign-offs
- Snapshot save/diff/restore preserving pre-rollback backup
- validate_project, track_foreshadowing, and count_words determinism
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


def run_script(script: str, args: list[str], expect_ok: bool = True) -> dict | str:
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if expect_ok and proc.returncode != 0:
        raise AssertionError(f"{script} failed ({proc.returncode}): {proc.stderr or proc.stdout}")
    if not expect_ok and proc.returncode == 0:
        raise AssertionError(f"{script} unexpectedly succeeded: {proc.stdout}")
    out = proc.stdout.strip()
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return out


def setup_project(base: Path) -> Path:
    proj = base / "novel_v13"
    for d in ("outline/chapter_outlines", "chapters", "codex/worldbook"):
        (proj / d).mkdir(parents=True, exist_ok=True)
    (proj / "NOVEL_STATUS.md").write_text("# 《断点测试》\n", encoding="utf-8")
    (proj / "codex/chapter_summaries.md").write_text("# 摘要\n", encoding="utf-8")
    (proj / "codex/timeline.md").write_text("# 时间线\n", encoding="utf-8")
    (proj / "codex/characters.md").write_text("# 人物\n", encoding="utf-8")
    (proj / "codex/worldbook.md").write_text(
        """# 世界书

| 词条ID | 词条名称 | 分类 | 触发关键词（别名/关联词） | 公开状态 | 文件位置（项目相对路径） | 出处 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| WB-001 | 南门 | 地理 | 南门 | `[正文已确立]` | `codex/worldbook.md` | 第 1 章 |

### [WB-001] 南门
- 内容：港口南门。
""",
        encoding="utf-8",
    )
    (proj / "codex/foreshadowing.md").write_text(
        """# 伏笔与暗线

## 一、长期暗线追踪表
| 编号 | 暗线名称 | 幕后真相 | 当前明面已露线索 | 最近推进章节 | 状态 | 计划引爆节点 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| S001 | 海港密约 | 真相A | 线索A | 第 1 章 | `[推进中]` | 卷末 |
| S002 | 废弃支线 | 真相B | 无 | 第 2 章 | `[已废弃]` | - |

## 二、具体伏笔与填坑台账
| 编号 | 伏笔简述 | 埋坑章节与原句线索 | 计划/建议回收时机 | 当前状态 | 推进/回收记录 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| F001 | 铜扣 | 第 1 章 | 第 10 章 | `[未填]` | - |
| F002 | 船票 | 第 2 章 | 第 5 章 | `[已回收]` | 第 5 章已收 |
""",
        encoding="utf-8",
    )
    return proj


def main() -> int:
    manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    ver_parts = tuple(int(x) for x in str(manifest.get("version", "0.0.0")).split(".")[:3])
    assert ver_parts >= (1, 3, 0), f"Expected >= 1.3.0, got {manifest.get('version')}"

    with tempfile.TemporaryDirectory(prefix="novel_studio_v13_") as tmp:
        proj = setup_project(Path(tmp))

        # 1. validate_project passes on clean project, catches duplicate ID & broken link & missing archive
        val_ok = run_script("validate_project.py", ["--project", str(proj), "--json"], expect_ok=True)
        assert val_ok["ok"] is True

        # Inject duplicate ID & broken link temporarily
        wb = proj / "codex/worldbook.md"
        orig_wb = wb.read_text(encoding="utf-8")
        wb.write_text(
            orig_wb
            + "\n| WB-001 | 重复词条 | 地理 | 重复 | `[正文已确立]` | `codex/worldbook.md` | 第 2 章 |\n"
            + "| WB-002 | 断链词条 | 物品 | 断链 | `[正文已确立]` | `codex/worldbook/missing.md` | 第 2 章 |\n",
            encoding="utf-8",
        )
        val_bad = run_script("validate_project.py", ["--project", str(proj), "--json"], expect_ok=False)
        assert any("Duplicate worldbook ID: WB-001" in e for e in val_bad["errors"])
        assert any("Broken worldbook index link: WB-002" in e for e in val_bad["errors"])
        wb.write_text(orig_wb, encoding="utf-8")

        # 2. Interrupt #1: Waiting for author outline confirmation
        outline = proj / "outline/chapter_outlines/ch035.md"
        outline.write_text("# 第 35 章细纲 v1\n- 场景1\n", encoding="utf-8")
        run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "set-outline"])
        st1 = run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "check"], expect_ok=False)
        assert st1["resume_action"] == "await_author_outline_confirmation"
        assert st1["author_confirmed_revision"] is None

        # Confirm outline, then externally edit outline -> old confirmation MUST be invalidated
        run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "confirm-outline"])
        outline.write_text("# 第 35 章细纲 v2（作者外部修改）\n- 新增场景2\n", encoding="utf-8")
        st1b = run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "check"], expect_ok=False)
        assert st1b["author_confirmed_revision"] is None
        assert st1b["resume_action"] == "await_author_outline_confirmation"
        run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "confirm-outline"])

        # 3. Interrupt #2: Mid-revision + Snapshot save/restore preserving pre-rollback version
        ch35 = proj / "chapters/ch035.md"
        ch35.write_text("# 第 35 章\n\n第一版初稿：阿宁推开木门，Hello World。\n", encoding="utf-8")
        run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "set-draft"])
        run_script("manage_snapshot.py", ["--project", str(proj), "--chapter", "35", "save", "--label", "draft-v1"])

        ch35.write_text("# 第 35 章\n\n第二版精修稿：阿宁推开沉重的木门，Hello World。\n", encoding="utf-8")
        run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "set-draft", "--stage", "review"])
        run_script("manage_snapshot.py", ["--project", str(proj), "--chapter", "35", "save", "--label", "draft-v2"])

        # Restore draft-v1 and verify pre-rollback backup still holds draft-v2
        res_info = run_script("manage_snapshot.py", ["--project", str(proj), "--chapter", "35", "restore", "--label", "draft-v1"])
        assert res_info["pre_restore_backup"] is not None
        assert "第二版精修稿" in (proj / res_info["pre_restore_backup"]).read_text(encoding="utf-8")
        assert "第一版初稿" in ch35.read_text(encoding="utf-8")

        # Restore draft-v2 as final and sign off
        run_script("manage_snapshot.py", ["--project", str(proj), "--chapter", "35", "restore", "--label", "draft-v2"])
        run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "sign-off"])
        run_script("manage_snapshot.py", ["--project", str(proj), "--chapter", "35", "save", "--label", "final-v3"])

        # 4. Interrupt #3: 3 of 5 archives done, then crash & resume, then idempotent re-run
        for key in ("chapter_summaries", "timeline", "foreshadowing"):
            run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "mark-archive", "--archive", key])

        st3 = run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "check"], expect_ok=False)
        assert st3["archive_done"] == ["chapter_summaries", "timeline", "foreshadowing"]
        assert st3["archive_pending"] == ["worldbook", "characters"]
        assert st3["resume_action"] == "complete_pending_archives:worldbook,characters"

        # Finish remaining 2 archives
        for key in ("worldbook", "characters"):
            run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "mark-archive", "--archive", key])
        st_done = run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "check"], expect_ok=True)
        assert st_done["ok"] is True
        assert st_done["resume_action"] == "completed"

        # Re-run archiving on all 5 -> must be strictly idempotent
        state_before = (proj / "state/ch035.json").read_text(encoding="utf-8")
        for key in ("chapter_summaries", "timeline", "foreshadowing", "worldbook", "characters"):
            noop = run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "mark-archive", "--archive", key])
            assert noop["idempotent_noop"] is True
        state_after = (proj / "state/ch035.json").read_text(encoding="utf-8")
        assert state_before == state_after

        # External prose edit after archiving -> invalidates sign-off & archives
        ch35.write_text("# 第 35 章\n\n作者事后改了一句。\n", encoding="utf-8")
        st_stale = run_script("check_archive.py", ["--project", str(proj), "--chapter", "35", "check"], expect_ok=False)
        assert st_stale["approved_revision"] is None
        assert st_stale["resume_action"] == "run_stage_6_final_signoff"

        # 5. track_foreshadowing: next IDs & exclude [已回收]/[已废弃]
        nxt_f = run_script("track_foreshadowing.py", ["--project", str(proj), "next-id", "--prefix", "F"])
        nxt_s = run_script("track_foreshadowing.py", ["--project", str(proj), "next-id", "--prefix", "S"])
        assert nxt_f["next_id"] == "F003"
        assert nxt_s["next_id"] == "S003"
        frep = run_script("track_foreshadowing.py", ["--project", str(proj), "report"])
        active_ids = {it["id"] for it in frep["active_reminders"]}
        assert active_ids == {"S001", "F001"}
        assert frep["closed_excluded_count"] == 2

        # 6. count_words: deterministic CJK + English mixed count
        mixed = proj / "chapters/ch036.md"
        mixed.write_text("# 第 36 章：Mixed Test\n\n阿宁拿着 API-v2 的钥匙，说了句 Hello world！\n", encoding="utf-8")
        cw1 = run_script("count_words.py", ["--file", str(mixed)])
        cw2 = run_script("count_words.py", ["--file", str(mixed)])
        assert cw1 == cw2
        assert cw1["cjk_chars"] == 10
        assert cw1["latin_words"] == 3  # API-v2, Hello, world
        assert cw1["mixed_word_count"] == 13
        assert cw1["methodology"]["headings_excluded"] is True

    print("V1.3_VERIFICATION_PASSED: crash recovery, idempotent archiving, snapshots, validation & counters OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
