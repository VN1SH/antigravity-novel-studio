"""Acceptance verification for Novel Studio v1.4.0:
1. Point-in-time character knowledge replay (Chapter 33 audited AFTER Chapter 40
   still reflects protagonist believing the lie & not knowing K001/K003).
2. Automated historical rewrite impact tracking (editing Chapter 35 gift flags
   Chapter 42 + codex files while leaving unrelated Chapter 38 untouched).
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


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
    assert ver_parts >= (1, 4, 0), f"Expected >= 1.4.0, got {manifest.get('version')}"

    with tempfile.TemporaryDirectory(prefix="novel_studio_v14_") as tmp:
        proj = Path(tmp) / "novel_v14"
        for d in ("chapters", "codex/worldbook"):
            (proj / d).mkdir(parents=True, exist_ok=True)

        # 1. Knowledge matrix with K001/K002/K003 and Ch 30, 31, 32, and Ch 40 events
        (proj / "codex/knowledge_matrix.md").write_text(
            """# 人物认知矩阵

## 一、当前认知快照
| 事实 ID | 客观情况 | 读者 | 主角 | 宰相 | 依据 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| K001 | 皇帝已死 | 已知 | 已知 | 已知 | 第 30 章宰相目睹，第 40 章主角得知 |
| K002 | “皇帝养病”是谎言 | 知道是假的 | 知道是假的 | 明知为假，主动散布 | 第 32 章传话，第 40 章识破 |
| K003 | 皇后是凶手 | 未知 | 未知 | 怀疑，未获证实 | 大纲真相，第 31 章仅出现疑点 |

## 二、认知变更历史日志
| 事实 ID | 获知章节 | 场景 | 主体 | 新认知状态 | 获知途径 | 信息来源 | 确信程度 | 允许透露范围 | 证据位置 |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| K001 | 30 | S1 | 读者 | 已知 | 旁观 | 寝殿现场 | 确信 | 仅读者/宰相 | chapters/ch030.md |
| K001 | 30 | S1 | 宰相 | 已知 | 目睹 | 寝殿现场 | 确信 | 严禁外泄 | chapters/ch030.md |
| K001 | 30 | S1 | 主角 | 未知 | - | - | 无 | 不可知晓 | - |
| K003 | 31 | S2 | 宰相 | 怀疑，未获证实 | 推理 | 药渣疑点 | 怀疑 | 仅内心 | chapters/ch031.md |
| K003 | 31 | S2 | 主角 | 未知 | - | - | 无 | 不可知晓 | - |
| K002 | 32 | S1 | 读者 | 知道是假的 | 上帝视角 | 对照第30章 | 确信 | 读者已知 | chapters/ch032.md |
| K002 | 32 | S1 | 宰相 | 明知为假，主动散布 | 蓄意欺骗 | 自己编造 | 确信 | 仅对外宣称养病 | chapters/ch032.md |
| K002 | 32 | S1 | 主角 | 信以为真 | 听闻传话 | 宰相亲信 | 相信 | 可转述养病 | chapters/ch032.md |
| K001 | 40 | S3 | 主角 | 已知 | 查获密信 | 密室账册 | 确信 | 可与盟友讨论 | chapters/ch040.md |
| K002 | 40 | S3 | 主角 | 知道是假的 | 查获密信 | 密室账册 | 确信 | 可当面对质 | chapters/ch040.md |
""",
            encoding="utf-8",
        )

        # Replay as of Chapter 33 (MUST NOT leak Chapter 40 knowledge!)
        snap33 = run_script(
            "track_knowledge_impact.py",
            ["--project", str(proj), "snapshot", "--chapter", "33"],
        )
        by_id33 = {f["fact_id"]: f["subjects"] for f in snap33["facts"]}
        assert by_id33["K001"]["读者"]["state"] == "已知"
        assert by_id33["K001"]["宰相"]["state"] == "已知"
        assert by_id33["K001"]["主角"]["state"] == "未知"
        assert by_id33["K002"]["读者"]["state"] == "知道是假的"
        assert by_id33["K002"]["主角"]["state"] == "信以为真"
        assert by_id33["K003"]["主角"]["state"] == "未知"
        assert by_id33["K003"]["宰相"]["state"] == "怀疑，未获证实"

        # Replay as of Chapter 40 -> protagonist now knows K001 & K002
        snap40 = run_script(
            "track_knowledge_impact.py",
            ["--project", str(proj), "snapshot", "--chapter", "40", "--character", "主角"],
        )
        by_id40 = {f["fact_id"]: f["subjects"] for f in snap40["facts"]}
        assert by_id40["K001"]["主角"]["state"] == "已知"
        assert by_id40["K002"]["主角"]["state"] == "知道是假的"
        assert by_id40["K003"]["主角"]["state"] == "未知"

        # 2. Historical rewrite impact tracking: Ch 35 gift edited -> flags Ch 42, leaves Ch 38 untouched
        (proj / "chapters/ch035.md").write_text(
            "# 第 35 章\n\n老钟把一枚刻有“归潮”的铜扣赠予阿宁。\n", encoding="utf-8"
        )
        (proj / "chapters/ch038.md").write_text(
            "# 第 38 章\n\n集市上阳光很好，阿宁买了一笼热包子就回客栈休息了。\n", encoding="utf-8"
        )
        (proj / "chapters/ch042.md").write_text(
            "# 第 42 章\n\n南门守吏拦车，阿宁取出袖中旧扣，守吏立刻放行。\n", encoding="utf-8"
        )
        (proj / "codex/worldbook.md").write_text(
            "| 词条ID | 词条名称 | 分类 | 触发关键词（别名/关联词） | 公开状态 | 文件位置（项目相对路径） | 出处 |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"
            "| WB-023 | 归潮铜扣 | 物品 | 归潮铜扣, 归潮, 旧扣 | `[正文已确立]` | `codex/worldbook/items.md` | 第 35 章 |\n",
            encoding="utf-8",
        )
        (proj / "codex/worldbook/items.md").write_text(
            "### [WB-023] 归潮铜扣\n- 来源：第 35 章赠物。\n", encoding="utf-8"
        )
        (proj / "codex/characters.md").write_text(
            "## 阿宁\n- 持有关键物品：归潮铜扣（第 35 章）\n", encoding="utf-8"
        )

        imp = run_script(
            "track_knowledge_impact.py",
            ["--project", str(proj), "impact", "--chapter", "35", "--id", "WB-023"],
        )
        all_flagged = imp["direct_chapter_impacts"] + imp["review_chapter_suspects"]
        assert any(c["file"] == "chapters/ch042.md" for c in all_flagged)
        assert "chapters/ch038.md" in imp["unaffected_chapters"]
        codex_files = {c["file"] for c in imp["affected_codex"]}
        assert "codex/characters.md" in codex_files
        assert "codex/worldbook/items.md" in codex_files

    print("V1.4_VERIFICATION_PASSED: point-in-time cognition replay & historical rewrite impact tracking OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
