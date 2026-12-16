<p align="right">
  <strong>简体中文</strong> | <a href="./README_EN.md">English</a>
</p>

# Novel Studio —— Antigravity 多 Agent 长篇小说创作工坊

一个基于 **Antigravity Swarm** 的开源长篇小说多 Agent 协同创作插件框架。

本插件只提供**通用协同架构、记忆管理机制与审校流转闭环**：
- **模型完全自由选择**：不绑定任何固定模型，开书或写作时可为每个角色自由指定任意可用模型（支持异构模型混搭）。
- **文风与审查标准完全自定义**：内置的 `codex/style_guide.md`（个人文风规范）与 `codex/review_criteria.md`（个人审查标准）均为空白模板，由你按自己的偏好和提示词自由填写。

---

## 核心特性

1. **四角色协同 + 主编全流程把关制**
   - **执行主编 / 编剧（`coordinator`，主代理）**：原则上不代写整章正文，负责立项讨论、大纲与分章细纲、全流程七阶段六道审核闸门并掌握唯一最终定稿权；仅在终审阶段对当前章极少数关键句享有受控“红笔亲修”例外（须记录改前、改后与理由），大段返修仍交写手。
   - **写手（`writer`）**：仅负责按定版细纲与你的 `codex/style_guide.md` 执笔正文和定向精修，不越权修改设定库。
   - **自定义审查官（`reviewer`，可选）**：全程完全只读，严格按你填写的 `codex/review_criteria.md` 与 `codex/style_guide.md` 输出带编号修改建议，由主编逐条裁决（✅ 采纳 / ❌ 驳回）后再交写手精修；未启用或 `review_criteria.md` 仅含空白模板占位符时自动跳过并记录跳过原因。
   - **客观档案员（`archivist`）**：绝对中立客观，不参与创作，负责维护五份档案（`chapter_summaries.md`、`timeline.md`、`foreshadowing.md`、`worldbook.md` 及拆分词条、`characters.md`），章前提醒填坑、章后查吃书并沉淀入库（无变化项显式记“已核对，无变化”）。
2. **酒馆式世界书（Lorebook）**
   - 汇总正文与大纲设定，采用 **`[常驻核心]` + `关键词触发索引表` + 分类词条** 结构；
   - 严格区分 **`[正文已确立]`** 与 **`[仅大纲·未公开]`**，防止写手提前剧透或角色凭空知晓未公开设定；
   - 档案员在章前充当活体“关键词触发引擎”，按索引中的**稳定词条 ID + 项目相对路径**精准捞取对应词条；当 `worldbook.md` 超过约 15 KB（15,360 UTF-8 字节）时支持按分类拆册，索引无断链、无重复 ID，并兼容旧单文件。
3. **L0–L3 分层记忆、两阶段检索与输入预算控制（面向 500+ 章超长篇）**
   - 将上下文划分为 **L0 核心铁律 / L1 近期全文（默认 3–5 章，可在 `NOVEL_STATUS.md` 按角色自定义）/ L2 当前剧情与未收伏笔 / L3 历史卷总览、拆分词条与原句召回**；每卷完结后旧章摘要退出每章必读，仅通过索引按需召回。
   - 细纲前（`pre-outline`）与细纲确认后（`post-outline`）执行**两次按需检索**，内置 Python 标准库脚本 `scripts/build_context.py` 支持别名扩展召回、自动去重、写手视角防剧透过滤与严格字符/UTF-8 字节预算统计。
4. **强制人工确认门禁 + 断点恢复与版本快照（`state/` + `history/`）**
   - 每章细纲出炉后强制暂停，等你确认后才通知写手开写，并支持你顺手植入 1–2 句私货台词/细节或直接丢入一段口述粗稿，由写手保真扩写、绝不磨平棱角；
   - 每章由 `state/chXXX.json`（原子写入 + SHA-256 摘要校验）维护权威进度，中断后可从正确步骤继续且归档幂等不重复；`history/chXXX/` 保留各版草稿、审校与定稿快照，回退前自动备份当前版本；
   - 主编在裁决与终审环节内置**「反磨平原则（Anti-Smoothing）」**与**「通用废话排查（Fluff Test）」**，防止精修越改越平庸冰冷。

---

## 安装方式

### 方式一：使用 Antigravity CLI 一键安装（推荐）

```bash
agy plugin install https://github.com/VN1SH/antigravity-novel-studio
```

### 方式二：手动克隆到全局插件目录

将本仓库克隆到 Antigravity 的全局插件目录（`~/.gemini/config/plugins/novel-studio`）：

#### Windows (PowerShell)
```powershell
git clone https://github.com/VN1SH/antigravity-novel-studio.git "$env:USERPROFILE\.gemini\config\plugins\novel-studio"
```

#### macOS / Linux
```bash
git clone https://github.com/VN1SH/antigravity-novel-studio.git ~/.gemini/config/plugins/novel-studio
```

安装完成后，插件会在 Antigravity 中自动发现并加载（你也可以在左侧边栏 **Skills & Customizations** 中随时查看或一键开关）。

---

## 快速上手

1. **选择主代理模型**：在 Antigravity 对话中切换你希望担任「主编 / 编剧」的模型。
2. **开书立项**：发送提示词：
   > 「我要开一本新小说，先帮我配置各角色模型并聊聊题材和大纲，再搭建项目与酒馆式世界书」
   - 主代理会先查询当前可用模型列表，让你自由为 `writer`、`reviewer`、`archivist` 指定各自模型，并记录到项目的 `NOVEL_STATUS.md` 中。
3. **填入你的个人文风与审查标准**：
   - 编辑项目中的 `codex/style_guide.md`：写入你自己的文风规范、写作偏好或参考样段；
   - （可选）编辑项目中的 `codex/review_criteria.md`：写入你自己的文本质检标准、禁用词或审校清单，供 `reviewer` 执行审查（若留空，可在创作时跳过或仅由主编把关）。
4. **逐章创作**：直接说「开始写第 X 章」，自动按**七阶段、六道闸门**闭环推进：
   ```text
   1. 章前简报：档案员提取接续点、人物状态、伏笔暗线与世界书词条
           ↓ [闸门 1：主编核查完整性与防剧透边界]
   2. 拟定细纲：主编按滑动窗口拟纲并收集作者原句或粗稿 ──→ 【作者明确确认当前版本，闸门 2 放行】
           ↓
   3. 执笔初稿：写手双模式执笔（细纲独立写 / 作者口述与粗稿保真扩写），提交带版本号初稿
           ↓
   4. 初稿一审：主编检查结构、信息差、推动力、废话排查、OOC 与干脆收尾
           ↓ [闸门 3：硬伤返修后复核通过]
   5. 专项审查与精修：审查官按你的 review_criteria.md 出编号意见，写手仅执行获准项
           ↓ [闸门 4：主编逐条裁决 ✅采纳 / ❌驳回，或记录跳过原因]
   6. 终审定稿：主编对照初稿、作者原句与精修稿做反磨平核验（受控红笔微调须留痕）
           ↓ [闸门 5：签发当前正文版本（唯一最终定稿人）]
   7. 归档交付：档案员核验事实并更新五份档案（若因矛盾修改正文则旧签发失效、须重跑阶段 6）
           ↓ [闸门 6：主编逐项核对五份档案后更新进度并交付]
   ```
5. **全书审计、存量补建与旧章改写**：随时调用 `novel-audit` 查吃书、盘点伏笔暗线、为存量小说幂等补齐全部五份档案（含 `characters.md`），或在修改已归档旧章时先列出受影响的档案与后续章节清单（`[待复核]`）供作者裁决。

---

## 标准小说项目目录结构

```text
<novel-project>/
├── NOVEL_STATUS.md                # 团队模型配置、章节进度与状态总览
├── outline/
│   ├── master_outline.md          # 总纲、分卷规划与核心暗线
│   └── chapter_outlines/          # 每章确认后的细纲存档
│       └── ch001.md
├── chapters/                      # 正文章节
│   └── ch001.md
├── state/                         # 单章权威状态（原子写入，支持断点恢复与外部改稿检测）
│   └── ch001.json
├── history/                       # 版本快照（draft-v1/v2、review、decisions、final 与回退前备份）
│   └── ch001/
└── codex/                         # 设定与记忆库
    ├── style_guide.md             # 【用户自定义】个人文风规范与写作偏好
    ├── review_criteria.md         # 【用户自定义】审查官质检标准（留空则跳过或按需启用）
    ├── worldbook.md               # 【档案员维护】酒馆式世界书（[常驻核心] + 关键词触发索引 + 词条）
    ├── chapter_summaries.md       # 【档案员维护】每章摘要与暗线总录（含卷级折叠总览）
    ├── characters.md              # 【档案员维护】人物动态档案与信息差
    ├── timeline.md                # 【档案员维护】时间线与大事记
    ├── foreshadowing.md           # 【档案员维护】长期暗线（Sxxx）与具体伏笔（Fxxx）台账
    ├── knowledge_matrix.md        # 【档案员维护】人物认知矩阵与变更日志（客观真相 / 读者 / 各角色分离）
    └── reader_experience.md       # 【主编维护】节奏、情绪与读者期待兑现台账（可选盲读配合）
```

---

## 内置 Skills 与标准库脚本

- **Skills**：`novel-init`（开书立项与预算配置）、`novel-chapter`（七阶段六道闸门协同创作）、`novel-audit`（全书查吃书、存量补建五份档案与旧章改写影响标记）、`novel-style`（样稿分析、按场景样段库、作者原句三级保护与候选偏好确认）
- **Python 标准库工具（`scripts/`，零第三方依赖，保留纯 Markdown 手工路径）**：
  - `build_context.py`：L0–L3 分层选材、别名召回、防剧透过滤与预算统计
  - `validate_project.py`：目录、章节编号、世界书 UTF-8 大小与索引引用校验
  - `check_archive.py`：`state/chXXX.json` 原子更新、外部改稿失效检测与五项归档幂等核查
  - `manage_snapshot.py`：`history/chXXX/` 快照保存、对比与安全回退（回退前自动备份）
  - `track_foreshadowing.py`：分配 `F/S` 编号与活跃伏笔催收（排除已回收/已废弃）
  - `track_knowledge_impact.py`：按任意章节/场景时间点还原人物认知矩阵，并自动追踪旧章改写对下游章节与档案的影响范围
  - `check_style_protection.py`：按场景挑选样段、`[逐字保留]` 原句核查与未确认候选偏好防泄漏检查
  - `build_reader_packet.py`：生成无剧透隔离盲读正文副本（严格排除大纲/世界书/台账/后续章）并检查情绪节奏重复
  - `workbench.py`：**v2.0 只读可视化工作台**（支持离线导出单文件 HTML 或本地只读 HTTP 预览），直接复用现有 Markdown/JSON 数据呈现「章节工作流 / 人物与认知图 / 双时间线（支持倒叙插叙）/ 伏笔看板」，每项均可一键定位原文与证据；支持 `--mode author` 与数据层彻底隔离的 `--mode reader --through-chapter N` 无剧透视图
  - `count_words.py`：中英混排确定性字数统计（附计算口径）

## License

MIT
