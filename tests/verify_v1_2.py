"""Acceptance verification for Novel Studio v1.2.0 (tiered memory & budgets).

Generates synthetic 50-, 300-, and 500-chapter novels in a temporary directory,
embeds a copper button engraved with '归潮' in Chapter 37, references only its
alias '旧扣' in the final chapter outline, and verifies:
  1. Chapter 37's exact original quote & file path are recalled via alias '旧扣'.
  2. Irrelevant old chapters are excluded and L1 chapters are not duplicated in L2.
  3. All roles (editor, writer, archivist) stay strictly within configured budgets.
  4. Writer context redacts unrevealed [仅大纲·未公开] secrets & subplot truths.
  5. Hard-constraint overflow is explicitly reported when L0 exceeds budget.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from build_context import build_context  # noqa: E402

SECRET_MARKER = "幕后主使其实是港务长老陈的孪生兄长"


def generate_synthetic_novel(base: Path, total_chapters: int) -> Path:
    proj = base / f"book_{total_chapters}"
    (proj / "chapters").mkdir(parents=True, exist_ok=True)
    (proj / "outline/chapter_outlines").mkdir(parents=True, exist_ok=True)
    (proj / "codex/worldbook").mkdir(parents=True, exist_ok=True)

    (proj / "NOVEL_STATUS.md").write_text(
        """# 《合成测试长篇》创作总览

## 各角色输入预算与近期窗口
| 角色 | 输入预算（字符） | 近期全文窗口（章） | 输出预留（字符） |
| :--- | :---: | :---: | :---: |
| 主编（`coordinator`） | 45000 | 5 | 6000 |
| 写手（`writer`） | 30000 | 4 | 6000 |
| 客观档案员（`archivist`） | 25000 | 2 | 4000 |
""",
        encoding="utf-8",
    )

    (proj / "codex/style_guide.md").write_text(
        "# 文风规范\n- 第三人称限知视角，节奏利落。\n", encoding="utf-8"
    )
    (proj / "outline/master_outline.md").write_text(
        "# 总纲\n- 当前卷：终局卷，主角阿宁重返南门调查港务黑幕。\n",
        encoding="utf-8",
    )
    (proj / "codex/characters.md").write_text(
        "# 人物动态档案\n\n## 阿宁\n- 定位：主角\n- 当前位置：南门外客栈\n",
        encoding="utf-8",
    )
    (proj / "codex/foreshadowing.md").write_text(
        f"""# 伏笔与暗线追踪台账

## 一、长期暗线追踪表
| 编号 | 暗线名称 | 幕后真相（仅主编/档案员可见） | 当前明面已露线索 | 最近推进章节 | 状态 | 计划引爆节点 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| S001 | 港务黑幕 | {SECRET_MARKER} | 南门放行异常 | 第 37 章 | `[推进中]` | 终局卷 |

## 二、具体伏笔与填坑台账
| 编号 | 伏笔简述 | 埋坑章节与原句线索 | 计划/建议回收时机 | 当前状态 | 推进/回收记录 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| F012 | 旧扣来历 | 第 37 章老钟赠物 | 终局卷 | `[未填]` | - |
""",
        encoding="utf-8",
    )

    (proj / "codex/worldbook.md").write_text(
        """# 《合成测试长篇》世界书（Lorebook）

## 一、[常驻核心]
- **时代与世界基调**：架空海港城邦，潮汐决定航线与城门开关。

---

## 二、词条关键词触发索引表

| 词条ID | 词条名称 | 分类 | 触发关键词（别名/关联词） | 公开状态 | 文件位置（项目相对路径） | 出处 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| WB-023 | 归潮铜扣 | 物品 | 归潮铜扣, 归潮, 旧扣, 豁口铜扣 | `[正文已确立]` | `codex/worldbook/items.md` | 第 37 章 |
| WB-099 | 港务密室 | 秘辛 | 港务黑幕, 密室, 孪生兄长 | `[仅大纲·未公开]` | `codex/worldbook/secrets.md` | 总纲 |
""",
        encoding="utf-8",
    )

    (proj / "codex/worldbook/items.md").write_text(
        """# 拆册：物品

### [WB-023] 归潮铜扣
- **分类**：物品
- **触发关键词**：`归潮铜扣`、`归潮`、`旧扣`、`豁口铜扣`
- **公开状态**：`[正文已确立]`
- **确立来源**：第 37 章
- **客观设定内容**：刻有“归潮”二字、背面带豁口的旧铜扣，可在危机时作为暗桩信物。
""",
        encoding="utf-8",
    )

    (proj / "codex/worldbook/secrets.md").write_text(
        f"""# 拆册：未公开秘辛

### [WB-099] 港务密室
- **分类**：秘辛
- **触发关键词**：`港务黑幕`、`密室`、`孪生兄长`
- **公开状态**：`[仅大纲·未公开]`
- **确立来源**：总纲
- **客观设定内容**：{SECRET_MARKER}。
""",
        encoding="utf-8",
    )

    # Create filler chapters (~3,000 chars each) and summaries (~180 chars each)
    filler_para = "潮水拍打着灰白色的石堤，码头的铁链在夜风里发出低沉的撞击声，商船的桅杆随浪轻微摇晃，港口的日常巡逻按部就班地推进。" * 45
    summary_blocks = [
        "# 《合成测试长篇》每章摘要与暗线总录\n",
        "## 卷级折叠总览\n- 第一卷（第 1–100 章）：阿宁初入海港并结识老钟。\n- 后续各卷：围绕海港航线与南门权争展开。\n\n---\n\n## 分章摘要流\n",
    ]
    for ch in range(1, total_chapters):
        if ch == 37:
            body = (
                "# 第 37 章：账房暗语\n\n"
                "夜雨敲打窗棂。老钟把一枚刻有“归潮”的铜扣压在账本底下，叮嘱阿宁不到危急关头绝不示人。\n\n"
                + filler_para[:2800]
            )
            summ = (
                "### 第 037 章：《账房暗语》\n"
                "- **核心事件**：老钟在账房将刻有“归潮”的铜扣交给阿宁作为暗桩信物。\n"
                "- **埋坑与暗线进展**：埋下 F012。\n"
            )
        else:
            body = f"# 第 {ch} 章：日常航程\n\n第 {ch} 章常规港口事务推进。\n\n{filler_para[:2900]}"
            summ = (
                f"### 第 {ch:03d} 章：《日常航程》\n"
                f"- **核心事件**：第 {ch} 章完成例行巡查与航线登记，人物状态平稳无重大突变，为后续剧情做常规铺垫。\n"
            )
        (proj / f"chapters/ch{ch:03d}.md").write_text(body, encoding="utf-8")
        summary_blocks.append(summ)

    (proj / "codex/chapter_summaries.md").write_text(
        "\n".join(summary_blocks), encoding="utf-8"
    )

    # Target chapter outline mentions ONLY the alias '旧扣' (not '归潮' and not '第 37 章')
    (proj / f"outline/chapter_outlines/ch{total_chapters:03d}.md").write_text(
        f"# 第 {total_chapters} 章细纲：南门试探\n\n"
        "- 出场人物：阿宁、守门官\n"
        "- 核心冲突：阿宁在南门出示藏在袖中的旧扣，试探港务黑幕背后的接头人。\n",
        encoding="utf-8",
    )
    return proj


def main() -> int:
    errors: list[str] = []
    reports: list[str] = []

    manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    ver_parts = tuple(int(x) for x in str(manifest.get("version", "0.0.0")).split(".")[:3])
    if ver_parts < (1, 2, 0):
        errors.append(f"plugin.json version expected >= 1.2.0, got {manifest.get('version')}")

    with tempfile.TemporaryDirectory(prefix="novel_studio_v12_") as tmp:
        tmp_path = Path(tmp)
        for total in (50, 300, 500):
            proj = generate_synthetic_novel(tmp_path, total)
            for role in ("editor", "writer", "archivist"):
                res = build_context(
                    project=proj,
                    chapter=total,
                    role=role,
                    phase="post-outline",
                    extra_queries=[],
                )
                if not res["within_budget"]:
                    errors.append(
                        f"[{total}ch/{role}] exceeded budget: {res['used_chars']}/{res['budget_chars']}"
                    )

                # Verify Chapter 37 original quote hit via alias '旧扣'
                ch37_items = [
                    it
                    for it in res["selected"]
                    if it["source"] == "chapters/ch037.md" and "归潮" in it["content"]
                ]
                if not ch37_items:
                    errors.append(
                        f"[{total}ch/{role}] failed to recall ch037 '归潮' quote via alias '旧扣'"
                    )

                # Verify irrelevant old chapters (e.g., ch010) are NOT loaded
                if any(it["source"] == "chapters/ch010.md" for it in res["selected"]):
                    errors.append(f"[{total}ch/{role}] loaded irrelevant chapters/ch010.md")

                # Verify L1 chapters are NOT duplicated inside L2 summaries
                l1_nums = {it["chapter"] for it in res["selected"] if it["tier"] == "L1"}
                for it in res["selected"]:
                    if it["tier"] == "L2" and "chapter_summaries.md" in it["source"]:
                        for n in l1_nums:
                            if f"### 第 {n:03d} 章" in it["content"]:
                                errors.append(
                                    f"[{total}ch/{role}] duplicate summary for L1 ch{n:03d}"
                                )

                # Verify spoiler redaction for writer
                if role == "writer":
                    joined = "\n".join(it["content"] for it in res["selected"])
                    if SECRET_MARKER in joined:
                        errors.append(
                            f"[{total}ch/writer] leaked unrevealed secret to writer!"
                        )

                reports.append(
                    f"  - {total:3d}ch | {role:9s} | {res['used_chars']:5d}/{res['budget_chars']} chars "
                    f"({res['used_utf8_bytes']}B) | selected={res['selected_count']} | "
                    f"omitted={res['omitted_count']} | ch37_recalled={bool(ch37_items)}"
                )

            # Verify hard-constraint overflow reporting on 50ch sample
            if total == 50:
                tiny = build_context(
                    project=proj,
                    chapter=total,
                    role="editor",
                    phase="post-outline",
                    extra_queries=[],
                    budget_override=10,
                )
                if not tiny["hard_constraint_overflow"]:
                    errors.append("Hard-constraint overflow was not reported when budget=10")

    if errors:
        print("V1.2_VERIFICATION_FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("V1.2_VERIFICATION_PASSED: 50/300/500-chapter alias recall, budgets & spoiler isolation OK")
    for line in reports:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
