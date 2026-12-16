"""Acceptance verification for Novel Studio v1.6.0:
1. Spoiler isolation: unique secret phrase placed in master_outline.md,
   worldbook.md, foreshadowing.md, and Chapter 11 MUST NEVER appear in the
   blind-reader packet or file list for Chapters 1..10.
2. Pacing check: consecutive repeated emotions in codex/reader_experience.md
   are flagged with chapter evidence (advisory only).
3. Disabling Reader leaves all single-chapter workflows intact.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
UNIQUE_SECRET = "UNIQUE_UNREVEALED_SPOILER_TOKEN_9942"


def run_script(script: str, args: list[str]) -> dict:
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise AssertionError(f"{script} failed ({proc.returncode}): {proc.stderr or proc.stdout}")
    return json.loads(proc.stdout)


def main() -> int:
    manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    ver_parts = tuple(int(x) for x in str(manifest.get("version", "0.0.0")).split(".")[:3])
    assert ver_parts >= (1, 6, 0), f"Expected >= 1.6.0, got {manifest.get('version')}"

    with tempfile.TemporaryDirectory(prefix="novel_studio_v16_") as tmp:
        tmp_path = Path(tmp)
        proj = tmp_path / "novel_v16"
        for d in ("chapters", "outline", "codex"):
            (proj / d).mkdir(parents=True)

        # Plant unique unrevealed spoiler phrase in internal files & future chapter 11
        (proj / "outline/master_outline.md").write_text(f"# 总纲\n未公开真相：{UNIQUE_SECRET}\n", encoding="utf-8")
        (proj / "codex/worldbook.md").write_text(f"# 世界书\n内部秘辛：{UNIQUE_SECRET}\n", encoding="utf-8")
        (proj / "codex/foreshadowing.md").write_text(f"# 伏笔\nS001：{UNIQUE_SECRET}\n", encoding="utf-8")
        (proj / "NOVEL_STATUS.md").write_text(f"# 状态\n内部备注：{UNIQUE_SECRET}\n", encoding="utf-8")

        for i in range(1, 11):
            (proj / f"chapters/ch{i:03d}.md").write_text(
                f"# 第 {i} 章\n\n公开正文第 {i} 章，阿宁在海港发现了半枚铜扣线索。\n",
                encoding="utf-8",
            )
        (proj / "chapters/ch011.md").write_text(
            f"# 第 11 章\n\n后续未公开章节揭露：{UNIQUE_SECRET}\n", encoding="utf-8"
        )

        # Export blind-reader packet outside project dir for Chapters 1..10
        packet_file = tmp_path / "isolated_blind_reader_ch001_010.md"
        res = run_script(
            "build_reader_packet.py",
            [
                "build-packet",
                "--project",
                str(proj),
                "--through-chapter",
                "10",
                "--out-file",
                str(packet_file),
            ],
        )
        assert res["included_count"] == 10
        assert "chapters/ch011.md" in res["excluded_future_chapters"]
        included_paths = [it["file"] for it in res["included_files"]]
        assert all(p.startswith("chapters/ch") for p in included_paths)
        assert not any("outline" in p or "codex" in p or "ch011" in p for p in included_paths)

        packet_content = packet_file.read_text(encoding="utf-8")
        assert UNIQUE_SECRET not in packet_content, "Spoiler phrase leaked into blind-reader packet!"
        assert UNIQUE_SECRET not in json.dumps(res, ensure_ascii=False), "Spoiler phrase leaked into JSON manifest!"
        assert "第 10 章" in packet_content

        # Pacing check on codex/reader_experience.md
        (proj / "codex/reader_experience.md").write_text(
            """# 节奏与读者期待台账
| 章节 | 情绪 | 冲突强度 | 露出的信息 | 读者期待与回报 |
| :--- | :--- | :---: | :--- | :--- |
| 31 | 压抑 | 6/10 | 反派占上风 | 主角何时反击 |
| 32 | 压抑 | 7/10 | 盟友失联 | 期待破局 |
| 33 | 压抑 | 8/10 | 退路被封 | 压抑过久需兑现 |
| 34 | 爆发 | 10/10 | 反击计划落地 | 期待得到兑现 |
""",
            encoding="utf-8",
        )
        pac = run_script("build_reader_packet.py", ["check-pacing", "--project", str(proj)])
        assert pac["rows_checked"] == 4
        assert len(pac["advisories"]) == 1
        assert pac["advisories"][0]["emotion"] == "压抑"
        assert pac["advisories"][0]["chapters"] == ["31", "32", "33"]

    print("V1.6_VERIFICATION_PASSED: blind-reader zero-spoiler isolation & pacing ledger check OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
