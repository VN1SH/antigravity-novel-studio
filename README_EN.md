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
   - **Editor-in-Chief / Screenwriter (`coordinator`, main agent)**: Rarely drafts full chapters directly. Leads brainstorming, master & chapter outlines, enforces **7 stages and 6 editorial gates**, and holds sole final sign-off authority. A controlled red-pen exception applies only during Stage 6 (Final Sign-Off) for a few key lines in the current chapter—with before/after text and rationale logged; substantial rewrites always go back to `writer`.
   - **Writer (`writer`)**: Drafts and revises chapters strictly in `chapters/` following approved outlines and your `codex/style_guide.md`. Supports **dual drafting modes**:
     - *Outline Drafting*: Writes from the approved beat sheet (incorporating any author-supplied lines, jokes, or personal details).
     - *Voice Dictation / Rough Draft Expansion*: Expands your spoken transcript or rough draft while preserving your raw voice and edges—never smoothing them into generic prose.
   - **Custom Reviewer (`reviewer`, optional)**: Strictly read-only throughout. Evaluates drafts against your own `codex/review_criteria.md` and `codex/style_guide.md`, returning numbered suggestions (`#1`, `#2`...) that the Editor triages (`Accept` / `Reject`) before anything reaches the Writer. Automatically skipped (with an explicit reason logged) when disabled or when `review_criteria.md` only contains blank template placeholders.
   - **Objective Archivist (`archivist`)**: Strictly neutral and non-creative. Maintains the **five core archives** (`chapter_summaries.md`, `timeline.md`, `foreshadowing.md`, `worldbook.md` + split files, and `characters.md`), explicitly logging `"Verified, no change"` for unchanged archives rather than fabricating entries.
2. **Lorebook-Style Worldbook (`codex/worldbook.md`)**
   - Organizes worldbuilding from both published chapters and outlines into **`[Always-On Core Rules]` + `Keyword Trigger Index` + categorized entries**.
   - Strictly separates **`[Canon / Revealed in Chapters]`** from **`[Outline Only / Unrevealed]`** to prevent accidental spoilers or characters knowing things they shouldn't.
   - Before each chapter, the Archivist acts as a live keyword-trigger engine, locating entries by **stable Entry ID + project-relative file path** in the index. When `worldbook.md` exceeds ~15 KB (15,360 UTF-8 bytes), it splits into category subfiles under `codex/worldbook/` with zero broken links or duplicate IDs while remaining compatible with single-file worldbooks.
3. **L0–L3 Tiered Memory, Two-Phase Retrieval & Input Budgets (500+ Chapter Scale)**
   - Organizes context into **L0 Core Rules / L1 Recent Full Chapters (default 3–5 chapters, configurable per role in `NOVEL_STATUS.md`) / L2 Current Arc & Open Foreshadowing / L3 Volume Rollups, Split Lorebook Entries & Exact Quote Recall**; completed volumes retire their per-chapter summaries from mandatory reads and stay archived for indexed L3 lookup.
   - Runs **two-phase retrieval** (`pre-outline` and `post-outline`) with the stdlib-only helper `scripts/build_context.py`, supporting alias-expanded quote recall, automatic L1/L2 deduplication, writer spoiler redaction, and strict character/UTF-8 byte budget tracking.
4. **Hard-Stop Outline Confirmation, Crash Recovery & Snapshots (`state/` + `history/`)**
   - Every chapter outline pauses for explicit author confirmation before drafting begins (with an optional slot to drop in your own dialogue, details, or rough draft).
   - Authoritative per-chapter state (`state/chXXX.json`, atomically written with SHA-256 checksums) enables safe crash recovery, detects external file edits (invalidating stale confirmations or sign-offs), and guarantees idempotent archiving; `history/chXXX/` preserves all drafts, reviews, decisions, and pre-restore backups.
   - Built-in **Fluff Test** and **Anti-Smoothing Rule** prevent revisions from polishing vivid lines into flat prose.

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
4. **Write chapter by chapter**: Say *"Start writing Chapter X"* to run the unified **7-stage, 6-gate** loop:
   ```text
   1. Pre-Chapter Brief: Archivist extracts handoff anchor, states, foreshadowing & Lorebook entries
           ↓ [Gate 1: Editor verifies completeness & spoiler boundaries]
   2. Chapter Outline: Editor drafts beat sheet & gathers optional author lines or rough draft ──→ [Author confirms current version, Gate 2 opens]
           ↓
   3. First Draft: Writer drafts from outline OR expands author rough draft, submitting a versioned draft
           ↓
   4. Structural Review: Editor audits plot, momentum, Fluff Test, info gaps, OOC & crisp ending
           ↓ [Gate 3: Major fixes revised & re-checked]
   5. Custom Review & Polish: Reviewer files numbered critiques per review_criteria.md; Writer applies approved items only
           ↓ [Gate 4: Editor triages Accept / Reject (blocking smoothing), or logs skip reason]
   6. Final Sign-Off: Editor compares draft, author lines & polished text (controlled red-pen edits logged)
           ↓ [Gate 5: Signs off current chapter version (sole final sign-off authority)]
   7. Archive & Delivery: Archivist checks continuity & updates all 5 archives (any prose edit invalidates prior sign-off and re-runs Stage 6)
           ↓ [Gate 6: Editor verifies all 5 archives & updates NOVEL_STATUS.md]
   ```
5. **Audit, backfill, or revise archived chapters**: Run `novel-audit` anytime to check continuity, review open foreshadowing/subplots, idempotently backfill all 5 archives (including `characters.md`) for existing novels, or flag downstream archive/chapter impact (`[待复核]`) before modifying already-archived chapters.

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
├── state/                         # Authoritative per-chapter state (atomic writes & crash resume)
│   └── ch001.json
├── history/                       # Version snapshots (drafts, review, decisions, finals & backups)
│   └── ch001/
└── codex/                         # Long-form knowledge base
    ├── style_guide.md             # [User-Owned] Personal writing style guide
    ├── review_criteria.md         # [User-Owned] Custom reviewer checklist (optional)
    ├── worldbook.md               # [Archivist] Lorebook ([Always-On] + keyword index + entries)
    ├── chapter_summaries.md       # [Archivist] Per-chapter summaries & volume rollups
    ├── characters.md              # [Archivist] Dynamic character states & info gaps
    ├── timeline.md                # [Archivist] Chronological event log
    ├── foreshadowing.md           # [Archivist] Hidden subplots (Sxxx) & foreshadowing (Fxxx)
    ├── knowledge_matrix.md        # [Archivist] Character knowledge matrix & append-only cognition log
    └── reader_experience.md       # [Editor] Pacing, emotion & reader expectation ledger
```

---

## Included Skills & Stdlib Scripts

- **Skills**: `novel-init`, `novel-chapter`, `novel-audit`, `novel-style` (sample prose analysis, scene-tagged style samples, 3-tier author-line protection, and confirmed candidate preferences)
- **Python Stdlib Tools (`scripts/`, zero third-party dependencies; manual Markdown workflow remains supported)**:
  - `build_context.py`: L0–L3 context builder with alias recall, spoiler redaction, and budget tracking
  - `validate_project.py`: Project structure, numbering, worldbook UTF-8 byte size, and index integrity validator
  - `check_archive.py`: Atomic `state/chXXX.json` state manager, external-edit invalidation, and idempotent 5-archive verifier
  - `manage_snapshot.py`: `history/chXXX/` snapshot save, diff, and safe restore (auto-backs up live draft before rollback)
  - `track_foreshadowing.py`: `Fxxx`/`Sxxx` ID allocator and open-thread reminders (excludes closed/abandoned threads)
  - `track_knowledge_impact.py`: Point-in-time character knowledge replay (`snapshot`) and automated downstream rewrite impact analysis (`impact`)
  - `check_style_protection.py`: Scene-matched sample selector, `[逐字保留]` verbatim author-line guard, and unconfirmed candidate-rule leak checker
  - `build_reader_packet.py`: Spoiler-free blind-reader packet exporter (strictly excludes outlines/codex/future chapters) & pacing ledger analyzer
  - `workbench.py`: **v2.0 Read-Only Visual Workbench** (export standalone HTML or run local read-only HTTP server) displaying Chapter Workflow, Character & Knowledge Graph (with chapter slider), Dual Timeline (narrative vs. story order with flashback flags), and Foreshadowing Board with direct source/evidence lookup; physically strips spoilers in `--mode reader --through-chapter N`
  - `count_words.py`: Deterministic CJK/English mixed word counter with explicit methodology

## License

MIT
