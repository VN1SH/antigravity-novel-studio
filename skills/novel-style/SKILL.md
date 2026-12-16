---
name: novel-style
description: >-
  Use this skill when the user wants to analyze their own approved sample prose
  to extract personal writing habits into codex/style_guide.md, manage
  scene-tagged sample libraries in codex/style_samples/index.md, protect
  verbatim author lines against smoothing, or review candidate style
  preferences derived from repeated edits before promoting them into long-term
  rules.
---

# 作者文风分析、场景样段库与原句保护（主编辅助）

本技能帮助作者把“只可意会”的个人写作手感沉淀为可复用的项目规范，同时严格防止把单章特征或单次修改错误泛化成全书硬规则。

## 四项核心能力

### 1. 分析作者认可的样稿（不强行泛化）
当作者提供自己写过或认可的样稿片段时，逐项分析以下维度：
- **句长变化与断句习惯**（长短句交替、单句成段、口语停顿）
- **对白比例与风格**（直白/含蓄、口癖、方言、打断方式）
- **视角距离**（贴身限知 / 稍远客观）
- **心理与动作描写配比**
- **幽默感、转场方式与章尾收束习惯**

> **防过度泛化铁律**：每条观察**必须附原文片段与适用场景**（例如“仅适用于轻松日常对话”或“仅适用于紧张对峙场景”），严禁把某一章的局部特征直接推成全书铁律。

### 2. 按场景维护样段库（`codex/style_samples/index.md`）
- 在 `codex/style_samples/` 下按场景归档作者认可的代表段落（如战斗、日常、感情、压抑、幽默等），并在 `codex/style_samples/index.md` 记录**场景标签、文件路径、来源版本与一句话质感说明**。
- 单章开写前，写手可通过 `scripts/check_style_protection.py select-samples --project <dir> --scene <标签> --limit 2` 只读取少量相近场景样本对齐语感，**严禁照抄样段原情节或原桥段**。

### 3. 保护作者原句（三级标记）
在作者提供粗稿、口述稿或私货台词时，明确区分三个保护级别：
- **`[逐字保留]`**：终审阶段执行严格逐字核查（可调用 `scripts/check_style_protection.py check-verbatim`），写手与审查官均不得改写，除非作者明确授权；
- **`[保留语气]`**：允许补充画面或微调衔接，但必须保留原句中的方言、断句、口头禅与情绪棱角；若审查官提出书面化替换，主编直接驳回；
- **`[可自由扩写]`**：仅作为情节/意象方向参考，写手可自由发挥。

> 终审（阶段 6）对照作者粗稿、初稿与精修稿，列出指定原句的变化与原因；**只有作者明确标记 `[逐字保留]` 的内容才做逐字检查**。

### 4. 从修改记录提炼候选偏好（先确认再入长期规范）
- 若作者在多章修改中反复做出同方向调整（例如多次把泛化心理描写改为简短克制动作），主编可将其记入 `codex/style_candidates.md`，状态标为 **`[待确认]`**，并注明触发次数、前后对照实例与适用场景。
- **单次修改绝不自动变成全书规则**：未获作者明确确认的候选偏好严禁写入 `codex/style_guide.md`（可用 `scripts/check_style_protection.py check-candidates` 核验）；经作者确认后才升格写入正式规范，且随时允许撤销。
