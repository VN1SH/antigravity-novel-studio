<p align="right">
  <a href="./README.md">简体中文</a> | <strong>English</strong>
</p>

# Novel Studio — Multi-Agent Long-Form Novel Writing Plugin for Antigravity

An open-source multi-agent collaborative novel-writing framework built on **Antigravity Swarm**.

This plugin focuses purely on **multi-agent orchestration, long-context memory architecture, and editorial quality gates**:
- **Model-Agnostic (BYO Models)**: No hardcoded models. Freely assign any available model to each role (Editor-in-Chief, Writer, Reviewer, Archivist) for heterogeneous multi-model collaboration.
- **User-Owned Style & Review Criteria**: Both `codex/style_guide.md` (your personal writing style guide) and `codex/review_criteria.md` (your custom prose review rubric) ship as clean blank templates so every writer brings their own voice and rules.

---

## Key Features

1. **4-Role Collaboration + Editor-in-Chief Gatekeeping**
   - **Editor-in-Chief / Screenwriter (`coordinator`, main agent)**: Rarely drafts full chapters directly. Leads brainstorming, master & chapter outlines, enforces **6 editorial gates** (Pre-chapter brief check, Outline approval, Structural first review, Reviewer critique triage, Sole final sign-off with anti-smoothing check, Post-chapter archive verification), and holds sole final sign-off authority.
   - **Writer (`writer`)**: Drafts and revises chapters strictly in `chapters/` following approved outlines and your `codex/style_guide.md`. Supports **dual drafting modes**:
     - *Outline Drafting*: Writes from the approved beat sheet (incorporating any author-supplied lines, jokes, or personal details).
     - *Voice Dictation / Rough Draft Expansion*: Expands your spoken transcript or rough draft while preserving your raw voice and edges—never smoothing them into generic prose.
   - **Custom Reviewer (`reviewer`, optional)**: Strictly read-only. Evaluates drafts against your own `codex/review_criteria.md` and `codex/style_guide.md`, returning numbered suggestions (`#1`, `#2`...) that the Editor triages (`Accept` / `Reject`) before anything reaches the Writer.
   - **Objective Archivist (`archivist`)**: Strictly neutral and non-creative. Maintains the Lorebook-style worldbook, per-chapter summaries, timeline, character states/information gaps, and foreshadowing/subplot trackers.
2. **Lorebook-Style Worldbook (`codex/worldbook.md`)**
   - Organizes worldbuilding from both published chapters and outlines into **`[Always-On Core Rules]` + `Keyword Trigger Index` + categorized entries**.
   - Strictly separates **`[Canon / Revealed in Chapters]`** from **`[Outline Only / Unrevealed]`** to prevent accidental spoilers or characters knowing things they shouldn't.
   - Before each chapter, the Archivist acts as a live keyword-trigger engine, pulling only the relevant worldbook entries into context. Automatically splits into category subfiles when the worldbook grows large.
3. **Long-Novel Sliding Window Protocol**
   - Built for 100k+ word novels without blowing up context: when writing Chapter N, the **Editor reads the latest 10–15 full chapters** and the **Writer reads the latest 5–10 full chapters**, while earlier history is seamlessly bridged via `codex/chapter_summaries.md` (per-chapter summaries + volume rollups) and triggered Lorebook entries.
4. **Hard-Stop Outline Confirmation & Anti-Smoothing Gates**
   - Every chapter outline pauses for explicit author confirmation before drafting begins (with an optional slot to drop in your own dialogue, details, or rough draft).
   - Built-in **Fluff Test** (cuts generic paragraphs that could be copy-pasted into any other novel in the same genre) and **Anti-Smoothing Rule** (rewriting means reorganizing structure and cutting fluff—never polishing vivid, rough lines into flat, lifeless prose).

---

## Installation

### Option 1: One-Line Install via Antigravity CLI (Recommended)

```bash
agy plugin install https://github.com/VN1SH/antigravity-novel-studio
```

### Option 2: Manual Clone into Global Plugins Directory

#### Windows (PowerShell)
```powershell
git clone https://github.com/VN1SH/antigravity-novel-studio.git "$env:USERPROFILE\.gemini\config\plugins\novel-studio"
```

#### macOS / Linux
```bash
git clone https://github.com/VN1SH/antigravity-novel-studio.git ~/.gemini/config/plugins/novel-studio
```

Antigravity automatically discovers and loads the plugin. You can inspect or toggle it anytime under **Skills & Customizations**.

---

## Quick Start

1. **Choose your main agent model**: Select whichever model you prefer as your Editor-in-Chief in Antigravity.
2. **Initialize a new novel**: Start a conversation with:
   > "I want to start a new novel. Help me configure the models for each role, brainstorm the premise and outline, and initialize the project with a Lorebook worldbook."
   - The Coordinator checks available models via Swarm, lets you assign models for `writer`, `reviewer`, and `archivist`, and saves them to `NOVEL_STATUS.md`.
3. **Add your own style & review rules**:
   - Fill in `codex/style_guide.md` with your POV, tone, pacing preferences, or reference passages.
   - *(Optional)* Fill in `codex/review_criteria.md` with your own editorial checklist for `reviewer` (leave blank to skip the independent reviewer and rely on the Editor alone).
4. **Write chapter by chapter**: Say *"Start writing Chapter X"* to run the full closed loop:
   ```text
   1. Archivist Pre-Chapter Brief (Lorebook keyword triggers + character info gaps + open foreshadowing/subplots)
           ↓ [Editor Gate 1: Verify brief accuracy & spoiler boundaries]
   2. Editor Drafts Chapter Outline ──→ [HARD STOP: Wait for author approval + optional author anchors/rough draft]
           ↓ [Editor Gate 2: Finalize outline & lean writing brief]
   3. Writer Drafts Chapter (Outline Mode OR Voice/Rough-Draft Fidelity Expansion Mode)
           ↓ [Editor Gate 3: Structural review — plot, momentum, Fluff Test, OOC, spoiler check, crisp ending]
   4. (Optional) Reviewer Audits Draft Against Your review_criteria.md
           ↓ [Editor Gate 4: Triage each suggestion (Accept / Reject, blocking smoothing & nitpicks) → Writer revises]
   5. [Editor Gate 5: Final read-through, Anti-Smoothing check & Sole Final Sign-Off]
           ↓ (No archiving without Editor sign-off)
   6. Archivist Audits Continuity & Updates 5 Memory Files (Summary / Timeline / Foreshadowing & Subplots / Worldbook / Characters)
           ↓ [Editor Gate 6: Verify archive accuracy & deliver final chapter report]
   ```
5. **Audit or backfill existing novels**: Run the `novel-audit` skill anytime to check for continuity errors, review open foreshadowing/subplots, or retroactively build `chapter_summaries.md` and `worldbook.md` from already-written chapters.

---

## Standard Project Structure

```text
<novel-project>/
├── NOVEL_STATUS.md                # Model assignments, chapter progress & status overview
├── outline/
│   ├── master_outline.md          # Master outline, volume arcs & hidden subplots
│   └── chapter_outlines/          # Approved chapter beat sheets
│       └── ch001.md
├── chapters/                      # Manuscript chapters
│   └── ch001.md
└── codex/                         # Long-form knowledge base
    ├── style_guide.md             # [User-Owned] Personal writing style guide
    ├── review_criteria.md         # [User-Owned] Custom reviewer checklist (optional)
    ├── worldbook.md               # [Archivist] Lorebook ([Always-On] + keyword index + entries)
    ├── chapter_summaries.md       # [Archivist] Per-chapter summaries & volume rollups
    ├── characters.md              # [Archivist] Dynamic character states & info gaps
    ├── timeline.md                # [Archivist] Chronological event log
    └── foreshadowing.md           # [Archivist] Hidden subplots (Sxxx) & foreshadowing (Fxxx)
```

---

## Included Skills

- **`novel-init`**: Project initialization, per-role model selection, concept/outline brainstorming, and Lorebook/Codex scaffolding.
- **`novel-chapter`**: Full chapter production loop with Editor-in-Chief 6-gate control, sliding-window context, dual drafting modes, and outline confirmation hard stop.
- **`novel-audit`**: Continuity & plot-hole auditing, foreshadowing/subplot review, retroactive worldbook & chapter-summary generation for existing manuscripts, and custom-criteria prose review.

## License

MIT
