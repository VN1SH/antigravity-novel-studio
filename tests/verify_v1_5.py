"""Acceptance verification for Novel Studio v1.5.0:
- Verbatim [逐字保留] line protection catches formal/smoothed rewrites while
  allowing [保留语气] and [可自由扩写] flexibility.
- Scene-tagged style sample selection from codex/style_samples/index.md.
- Candidate preferences marked [待确认] never leak into formal codex/style_guide.md.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


def run_script(script: str, args: list[str], expect_ok: bool = True) -> dict:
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
    return json.loads(proc.stdout)


def main() -> int:
    manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    ver_parts = tuple(int(x) for x in str(manifest.get("version", "0.0.0")).split(".")[:3])
    assert ver_parts >= (1, 5, 0), f"Expected >= 1.5.0, got {manifest.get('version')}"
    assert (ROOT / "skills/novel-style/SKILL.md").is_file()

    with tempfile.TemporaryDirectory(prefix="novel_studio_v15_") as tmp:
        proj = Path(tmp) / "novel_v15"
        (proj / "chapters").mkdir(parents=True)
        (proj / "codex/style_samples").mkdir(parents=True)

        # 1. Dialect / rough draft anchor with [逐字保留] and [保留语气]
        anchors = proj / "anchors_ch012.md"
        anchors.write_text(
            "- [逐字保留] 你别瞎咧咧了，这事儿咱俩谁也跑不掉。\n"
            "- [保留语气] 门外雨下得跟瓢泼似的，他甩了甩袖子没接茬。\n"
            "- [可自由扩写] 写一下茶馆里众人噤声的气氛。\n",
            encoding="utf-8",
        )

        # Good chapter keeps verbatim line intact even if [保留语气] was slightly expanded
        ch_ok = proj / "chapters/ch012.md"
        ch_ok.write_text(
            "# 第 12 章\n\n门外雨砸在青石板上跟瓢泼似的。他甩了甩湿袖子，没接茬，只冷冷扔下一句：“你别瞎咧咧了，这事儿咱俩谁也跑不掉。”\n",
            encoding="utf-8",
        )
        v_ok = run_script(
            "check_style_protection.py",
            ["check-verbatim", "--anchors", str(anchors), "--chapter", str(ch_ok)],
            expect_ok=True,
        )
        assert v_ok["ok"] is True
        assert v_ok["verbatim_checked"] == 1
        assert v_ok["tone_advisory_count"] == 1

        # Smoothed/formalized rewrite breaks the verbatim line -> MUST fail!
        ch_smoothed = proj / "chapters/ch012_smoothed.md"
        ch_smoothed.write_text(
            "# 第 12 章\n\n他平静地说道：“请不要胡乱议论了，这件事我们两人都无法逃避。”\n",
            encoding="utf-8",
        )
        v_bad = run_script(
            "check_style_protection.py",
            ["check-verbatim", "--anchors", str(anchors), "--chapter", str(ch_smoothed)],
            expect_ok=False,
        )
        assert v_bad["ok"] is False
        assert len(v_bad["verbatim_missing"]) == 1

        # 2. Scene-tagged sample selection
        (proj / "codex/style_samples/daily_01.md").write_text("老板娘把茶碗往桌上一墩：“找零自个儿拿。”\n", encoding="utf-8")
        (proj / "codex/style_samples/index.md").write_text(
            "| 样本 ID | 适用场景标签 | 文件路径（项目相对路径） | 来源版本 | 一句话质感说明 |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| SS01 | 日常, 幽默 | `codex/style_samples/daily_01.md` | ch003-final-v2 | 口语短促 |\n",
            encoding="utf-8",
        )
        sel = run_script(
            "check_style_protection.py",
            ["select-samples", "--project", str(proj), "--scene", "日常", "--limit", "2"],
            expect_ok=True,
        )
        assert sel["matched_count"] == 1
        assert sel["samples"][0]["id"] == "SS01"
        assert sel["samples"][0]["exists"] is True

        # 3. Unconfirmed candidate rule must NOT be in codex/style_guide.md
        cand = proj / "codex/style_candidates.md"
        cand.write_text(
            "| 候选 ID | 候选规则描述 | 适用场景与触发实例 | 状态 |\n"
            "| :--- | :--- | :--- | :--- |\n"
            "| SC01 | 紧张场景优先用动作或留白替代心理描写 | 压抑场景 3 次 | `[待确认]` |\n",
            encoding="utf-8",
        )
        sg = proj / "codex/style_guide.md"
        sg.write_text("# 文风规范\n- 第三人称限知。\n", encoding="utf-8")
        c_ok = run_script(
            "check_style_protection.py",
            ["check-candidates", "--candidates", str(cand), "--style-guide", str(sg)],
            expect_ok=True,
        )
        assert c_ok["ok"] is True

        # If unconfirmed candidate leaks into style_guide.md -> MUST fail!
        sg.write_text("# 文风规范\n- 紧张场景优先用动作或留白替代心理描写\n", encoding="utf-8")
        c_bad = run_script(
            "check_style_protection.py",
            ["check-candidates", "--candidates", str(cand), "--style-guide", str(sg)],
            expect_ok=False,
        )
        assert c_bad["ok"] is False
        assert c_bad["leaked_into_style_guide"][0]["id"] == "SC01"

    print("V1.5_VERIFICATION_PASSED: verbatim line protection, scene samples & candidate-rule guard OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
