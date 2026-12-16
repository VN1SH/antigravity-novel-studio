---
name: novel-audit
description: >-
  Use this skill when the user wants to audit existing novel chapters for plot
  holes, continuity errors (吃书), character OOC/state drift, timeline conflicts,
  review all open foreshadowing threads and hidden subplots (伏笔与暗线盘点),
  rebuild or consolidate the Lorebook-style worldbook (酒馆式世界书), character
  profiles, and per-chapter summaries from existing chapters/outlines, track
  downstream impact when revising already-archived chapters, or run a
  user-defined prose review based on codex/review_criteria.md with Editor
  triage/veto.
---

# 全书审计：逻辑查吃书、存量补建五份档案、旧章改写影响标记与自定义审校

> **全量扫描边界**：日常单章创作（`novel-chapter`）采用 L0–L3 索引按需检索与输入预算控制；**全书通读扫描仅在本技能（显式全书审计或存量首次补建）时执行**，避免把全量阅读成本转嫁给日常章前/章后流程。

本流程由**执行主编（Coordinator）**统筹把关，按作者需要调度：
- **客观档案员（`archivist`，模型读取 `NOVEL_STATUS.md` 或由用户指定）**：负责事实核验、查吃书、伏笔与暗线盘点、补建/整理五份档案（`chapter_summaries.md`、`timeline.md`、`foreshadowing.md`、`worldbook.md` 及拆分词条、`characters.md`）与旧章改写影响范围排查；
- **自定义审查官（`reviewer`，可选，全程只读，模型由用户指定）**：严格按照用户自行编写的 `codex/review_criteria.md` 与 `codex/style_guide.md` 扫描目标章节；
- **执行主编（你）**：复核档案员报告、对审查官建议行使**合理采纳 / 不合理驳回**的裁决权、对修改后的正文执行重新终审签发，并汇总落地修补方案交由作者拍板。

## 执行步骤

### 第一步：识别审计模式、核对模型与检查审查标准
1. 读取项目 `NOVEL_STATUS.md` 中的模型配置（如尚未配置，先调用 `swarm(action="models")` 请用户自由指定，未指定则默认继承主模型）。
2. **空白审查标准统一判定（F07）**：`codex/review_criteria.md` 不存在、为空、或**仅含默认模板说明与占位符（如“（请填写……）”）而无有效可执行规则**，一律视为空白。
3. 确认本次审计模式：
   - **模式 A（逻辑查吃书 & 伏笔/暗线盘点）**：召唤 `archivist`。
   - **模式 B（存量小说补建/升级五份档案，F03）**：作者已有若干已写章节，由 `archivist` 逐章通读 `chapters/` 与 `outline/master_outline.md`，一次性补齐全部**五份档案**：
     1. `codex/chapter_summaries.md`（每章总结）
     2. `codex/timeline.md`（时间线）
     3. `codex/foreshadowing.md`（明坑 `Fxxx` + 暗线 `Sxxx`）
     4. `codex/worldbook.md`（含稳定词条 ID + 项目相对路径索引，准确区分 `[正文已确立]` 与 `[仅大纲·未公开]`；超过约 15 KB 即 15,360 UTF-8 字节时按分类拆册，确保无断链、无重复 ID，兼容旧单文件）
     5. **`codex/characters.md`**（从正文提取各出场人物的**当前位置、伤势/状态、持有物品、人物关系与认知/信息差**，每条附章节出处，正文无法确定的字段明确标为 `[待核实]`）
     - **幂等性要求**：若档案中已存在对应章节或角色条目，执行核对与增量合并更新，**严禁重复追加重复条目**。
   - **模式 C（按用户自定义标准执行专项文本审校，F07）**：若明确请求模式 C 但 `codex/review_criteria.md` 为空白，**必须先暂停并向作者索取有效审查标准**，不得凭空捏造规则；标准齐全时召唤 `reviewer` 扫描目标章节。
   - **模式 D（全套体检，F07）**：若 `reviewer` 已启用且 `codex/review_criteria.md` 有效，同时派发 `archivist` 与 `reviewer` 并行扫描目标章节；若 `reviewer` 未启用或 `codex/review_criteria.md` 为空白，**跳过专项审查并明确报告跳过原因**，继续完成 `archivist` 的全部一致性与档案审计。
   - **模式 E（可选隔离盲读模拟反馈，v1.6）**：每 5–10 章或卷末按需执行（关闭 `reader` 时完全不影响原有单章流程）：
     1. 使用 `scripts/build_reader_packet.py build-packet --project <dir> --through-chapter <N> --out-file <独立副本路径>` 生成**仅含截至第 N 章公开正文**的盲读副本，**严禁传入总纲、世界书、内部台账、后续正文或主编预期答案**；若宿主无法隔离工作区文件读取权限，须只传入裁剪后的正文副本并向作者注明该隔离限制；
     2. 由独立会话的 `reader` 角色盲读后输出：最期待的情节、最有吸引力的人物、想跳过的段落、对谜底的猜测（每个判断必须引用公开线索）以及是否愿意继续追读；
     3. 明确告知作者：**模拟反馈仅供参考，不代表真实读者数据，也不触发自动改稿**。

### 第二步：核对复用模型并派发审查任务
**复用前核对（F04）**：先调用 `swarm(action="status")`，逐一核对已有 `waiting` worker 的**项目、身份与当前模型**是否与 `NOVEL_STATUS.md` 一致。一致则直接复用；模型已变更时先保留未交付成果，再通过 `swarm(action="model", ...)` 切换或重建，**严禁静默沿用旧模型**；若宿主无法核验则如实报告限制。

1. **派给 `archivist`**（模式 A / B / D）：
   要求保持**绝对客观（只摆事实与原文证据，不擅自修改正文）**，输出《全书客观一致性、五份档案与伏笔暗线审计报告》：
   - **🔴 明确矛盾 / 疑似吃书项**：精确标注冲突涉及的两处章节与原句摘录（时间线、地点移动、道具、规则、信息差、以及正文与大纲冲突处）。**审计历史章节信息差时，须先通过 `scripts/track_knowledge_impact.py snapshot --chapter <目标章>` 还原当时认知状态，严禁用后续章节才揭晓的真相倒推误判早期章节**；记住“读者看过某句台词只证明角色说过这句话”。
   - **🟡 未填伏笔与幕后暗线盘点**：分别列出所有 `[未填]` / `[推进中]` 的明面伏笔（`Fxxx`）、幕后暗线（`Sxxx`）及正文中埋下但漏记的线索，按沉睡章数与紧迫度排序。
   - **📘 五份档案与世界书索引完备度检查**：核查 `chapter_summaries.md`、`timeline.md`、`foreshadowing.md`、`worldbook.md`（及拆分路径无断链/无重复 ID）、`characters.md` 是否覆盖全部已写章节与出场人物（模式 B 直接完成幂等补建）。

2. **派给 `reviewer`**（模式 C，或模式 D 且已启用并具备有效标准）：
   要求严格对照用户自己的 `codex/review_criteria.md` 与 `codex/style_guide.md` 逐章扫描，**全程只读不改正文**，输出带编号（`#1`, `#2`...）的修改建议清单提交主编裁决。

### 第三步：旧章改写影响标记流程（F06，适用于需要修改已归档旧章时）
当作者决定修改任何**已归档的历史章节**（例如删改第 35 章的赠物情节）时，**严禁直接覆盖旧章了事**，必须执行以下四步：
1. **记录变更基线**：先保留原章节正文（或留存副本/摘录），明确记录「变更前事实」与「变更后事实」；
2. **输出影响范围清单（标为 `[待复核]`）**：优先运行 `scripts/track_knowledge_impact.py impact --chapter <N> --keyword <变更实体/别名> --id <Kxxx/WB-xxx>`（无脚本环境则由 `archivist` 手工检索），自动列出所有受该事实影响的条目并标为 `[待复核]`：
   - 档案中涉及该事实的摘要、人物状态/持有物、时间线、伏笔/暗线、世界书词条与认知矩阵；
   - **所有后续章节（`ch > N`）中引用了该事实、物品、别名或前提的段落与原句行号**，明确区分 **`明确直接引用/矛盾`** 与 **`待核实推测`**；完全无关的章节保持原样、绝不波及；
3. **保留原正文交由作者裁决**：先将受影响的后续章节清单与修补选项呈交作者拍板（绝不未经确认自动篡改无关或后续正文）；
4. **重新签发与重建档案（F08）**：凡正文被改动的章节，**旧签发立即失效**，须由主编按 `novel-chapter` 阶段 6 重新终审签发新版正文，再由 `archivist` 用最新正文核对并更新全部受影响的五份档案（无变化项记“已核对，无变化”），经主编闸门 6 复核后收口。

### 第四步：主编审核裁决与向作者交付方案
你（主编）先核验档案员与审查官的全部产出，再向作者呈现清晰的执行方案：
1. **高危吃书修复选项**（如有）：针对每条 🔴 矛盾给出 1–2 个最小改动方案，**等作者拍板后再按第三步执行修改与重新签发**；若仅修复档案笔误且正文未改动，复核档案即可。
2. **伏笔与暗线填坑排期建议**（如有）：结合 `outline/master_outline.md` 规划后续各章分别推进哪些暗线、回收哪些伏笔。
3. **对自定义审查建议先行逐条裁决**（如有，或说明跳过原因）：标出 **✅ 合理采纳** 与 **❌ 不合理驳回**（附理由），经作者确认后再派 `writer` 按核准清单定向精修，并由你重新终审定稿与归档复核。
4. **五份档案核验确认**：向作者汇报本次补齐/更新的五份档案与世界书词条索引清单（含 `[待核实]` 字段汇总，方便作者确认）。
