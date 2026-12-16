#!/usr/bin/env python3
"""Tiered memory (L0-L3) context builder & budget controller for Novel Studio.

Uses Python standard library only. Selects role-scoped context for Editor,
Writer, Archivist, or Reviewer across pre-outline and post-outline retrieval
phases, supporting alias expansion through codex/worldbook.md (including split
worldbook files), spoiler filtering, deduplication, and strict budget control.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Default per-role budgets (character count) and recent full-chapter windows.
# Can be overridden in NOVEL_STATUS.md or via CLI flags.
DEFAULT_ROLE_CONFIG: dict[str, dict[str, int]] = {
    "editor": {
        "budget_chars": 45000,
        "output_reserve_chars": 6000,
        "recent_window": 5,
    },
    "writer": {
        "budget_chars": 30000,
        "output_reserve_chars": 6000,
        "recent_window": 4,
    },
    "archivist": {
        "budget_chars": 25000,
        "output_reserve_chars": 4000,
        "recent_window": 2,
    },
    "reviewer": {
        "budget_chars": 20000,
        "output_reserve_chars": 4000,
        "recent_window": 1,
    },
}


@dataclass
class ContextItem:
    tier: str  # L0, L1, L2, L3
    source: str  # project-relative path
    chapter: int | None
    reason: str
    content: str
    priority: int  # lower = higher priority
    hard_constraint: bool = False

    @property
    def chars(self) -> int:
        return len(self.content)

    @property
    def utf8_bytes(self) -> int:
        return len(self.content.encode("utf-8"))


@dataclass
class WorldbookEntry:
    entry_id: str
    name: str
    category: str
    keywords: list[str]
    status: str
    rel_path: str
    origin: str

    @property
    def is_unrevealed(self) -> bool:
        return "仅大纲" in self.status or "未公开" in self.status


def read_text(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")


def parse_role_config(project: Path, role: str) -> dict[str, int]:
    """Read optional role budget/window overrides from NOVEL_STATUS.md."""
    cfg = dict(DEFAULT_ROLE_CONFIG[role])
    status_path = project / "NOVEL_STATUS.md"
    if not status_path.is_file():
        return cfg

    role_aliases = {
        "editor": ("coordinator", "主编", "编剧", "editor"),
        "writer": ("writer", "写手"),
        "archivist": ("archivist", "档案员"),
        "reviewer": ("reviewer", "审查官"),
    }[role]

    for line in read_text(status_path).splitlines():
        s = line.strip()
        if not s.startswith("|") or s.startswith("| :---"):
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) < 4:
            continue
        row_key = cols[0].lower()
        if any(a in row_key for a in role_aliases):
            # Expected columns in budget table:
            # | 角色 | 输入预算（字符） | 近期全文窗口（章） | 输出预留（字符） |
            nums = [re.findall(r"\d+", c.replace(",", "")) for c in cols[1:4]]
            if nums[0] and "预算" not in cols[1] and int(nums[0][0]) >= 1000:
                cfg["budget_chars"] = int(nums[0][0])
            if len(nums) > 1 and nums[1] and int(nums[1][0]) <= 50:
                cfg["recent_window"] = int(nums[1][0])
            if len(nums) > 2 and nums[2] and int(nums[2][0]) >= 500:
                cfg["output_reserve_chars"] = int(nums[2][0])
    return cfg


def parse_worldbook_index(project: Path) -> tuple[str, list[WorldbookEntry]]:
    """Return (always_on_core_text, index_entries) from codex/worldbook.md."""
    wb_path = project / "codex/worldbook.md"
    if not wb_path.is_file():
        wb_path = project / "codex/world.md"
    text = read_text(wb_path)
    if not text:
        return "", []

    # Extract [常驻核心] section
    core_match = re.search(
        r"(##\s*一、\[常驻核心\].*?)(?=\n---|\n##\s*二、|\Z)", text, re.S
    )
    core_text = core_match.group(1).strip() if core_match else ""

    entries: list[WorldbookEntry] = []
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|") or s.startswith("| :---") or "词条ID" in s:
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) >= 6 and re.match(r"^WB-\d+$", cols[0]):
            kw_raw = cols[3].replace("`", "")
            keywords = [
                k.strip()
                for k in re.split(r"[,，、;/|]+", kw_raw)
                if k.strip()
            ]
            # Support both 7-col (with file path) and legacy 6-col (single file)
            if len(cols) >= 7:
                rel_path = cols[5].strip("`") or "codex/worldbook.md"
                origin = cols[6]
            else:
                rel_path = "codex/worldbook.md"
                origin = cols[5]
            entries.append(
                WorldbookEntry(
                    entry_id=cols[0],
                    name=cols[1],
                    category=cols[2],
                    keywords=keywords,
                    status=cols[4],
                    rel_path=rel_path,
                    origin=origin,
                )
            )
    return core_text, entries


def extract_worldbook_section(project: Path, entry: WorldbookEntry) -> str:
    """Read the specific ### [WB-xxx] block from its target file."""
    target = project / entry.rel_path
    text = read_text(target)
    if not text:
        return ""
    pattern = re.compile(
        rf"(###\s*\[{re.escape(entry.entry_id)}\].*?)(?=\n###\s*\[WB-|\n##\s+|\Z)",
        re.S,
    )
    m = pattern.search(text)
    return m.group(1).strip() if m else ""


def parse_chapter_num(path: Path) -> int | None:
    m = re.search(r"ch(\d+)\.md$", path.name, re.I)
    return int(m.group(1)) if m else None


def list_chapters(project: Path, before_chapter: int) -> list[tuple[int, Path]]:
    ch_dir = project / "chapters"
    if not ch_dir.is_dir():
        return []
    found: list[tuple[int, Path]] = []
    for p in ch_dir.glob("*.md"):
        num = parse_chapter_num(p)
        if num is not None and num < before_chapter:
            found.append((num, p))
    found.sort(key=lambda x: x[0])
    return found


def parse_chapter_summaries(project: Path) -> tuple[str, dict[int, str]]:
    """Return (volume_rollups_text, {chapter_num: summary_block})."""
    path = project / "codex/chapter_summaries.md"
    text = read_text(path)
    if not text:
        return "", {}

    vol_match = re.search(
        r"(##\s*卷级折叠总览.*?)(?=\n---|\n##\s*分章摘要流|\Z)", text, re.S
    )
    vol_text = vol_match.group(1).strip() if vol_match else ""

    summaries: dict[int, str] = {}
    blocks = re.split(r"(?=^###\s*第\s*\d+\s*章)", text, flags=re.M)
    for b in blocks:
        m = re.match(r"^###\s*第\s*(\d+)\s*章", b.strip())
        if m:
            summaries[int(m.group(1))] = b.strip()
    return vol_text, summaries


def filter_foreshadowing_for_role(text: str, role: str) -> str:
    """Keep active foreshadowing; strip unrevealed subplot truth for writer."""
    if not text:
        return ""
    out_lines: list[str] = []
    for line in text.splitlines():
        if "[已回收]" in line or "[已废弃]" in line:
            continue
        if role == "writer" and line.strip().startswith("|") and re.match(r"^\|\s*S\d+", line.strip()):
            cols = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cols) >= 6:
                # Redact column 2 (幕后真相) so writer never leaks unrevealed truth
                cols[2] = "[未公开真相，严禁提前剧透]"
                out_lines.append("| " + " | ".join(cols) + " |")
                continue
        out_lines.append(line)
    return "\n".join(out_lines).strip()


def extract_query_corpus(
    project: Path,
    chapter: int,
    phase: str,
    prev_chapters: list[tuple[int, Path]],
    extra_queries: list[str],
) -> str:
    """Build search corpus for pre-outline or post-outline retrieval."""
    parts: list[str] = list(extra_queries)
    if prev_chapters:
        last_text = read_text(prev_chapters[-1][1])
        parts.append(last_text[-800:])

    master = read_text(project / "outline/master_outline.md")
    if master:
        parts.append(master)

    foreshadow = read_text(project / "codex/foreshadowing.md")
    if foreshadow:
        parts.append(foreshadow)

    if phase == "post-outline":
        outline_path = project / f"outline/chapter_outlines/ch{chapter:03d}.md"
        if outline_path.is_file():
            parts.append(read_text(outline_path))
    return "\n".join(parts)


def find_matching_paragraphs(
    chapter_path: Path, terms: list[str]
) -> list[tuple[int, str, list[str]]]:
    """Return [(line_no, paragraph, matched_terms)] for paragraphs hitting terms."""
    text = read_text(chapter_path)
    if not text:
        return []
    hits: list[tuple[int, str, list[str]]] = []
    lines = text.splitlines()
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        matched = [t for t in terms if len(t) >= 2 and t in stripped]
        if matched:
            hits.append((idx, stripped, matched))
    return hits


def parse_chapter_refs(text: str) -> set[int]:
    return {int(m) for m in re.findall(r"第\s*(\d+)\s*章", text)}


def build_context(
    project: Path,
    chapter: int,
    role: str,
    phase: str,
    extra_queries: list[str],
    budget_override: int | None = None,
    recent_window_override: int | None = None,
) -> dict[str, Any]:
    cfg = parse_role_config(project, role)
    if budget_override is not None:
        cfg["budget_chars"] = budget_override
    if recent_window_override is not None:
        cfg["recent_window"] = recent_window_override

    budget = cfg["budget_chars"]
    recent_window = cfg["recent_window"]
    prev_chapters = list_chapters(project, chapter)
    recent_slice = prev_chapters[-recent_window:] if recent_window > 0 else []
    recent_nums = {num for num, _ in recent_slice}
    older_chapters = [(n, p) for n, p in prev_chapters if n not in recent_nums]

    core_text, wb_entries = parse_worldbook_index(project)
    vol_rollups, ch_summaries = parse_chapter_summaries(project)
    query_corpus = extract_query_corpus(
        project, chapter, phase, prev_chapters, extra_queries
    )

    candidates: list[ContextItem] = []

    # --- L0: Core rules, style guide, current chapter outline ---
    if core_text:
        candidates.append(
            ContextItem(
                tier="L0",
                source="codex/worldbook.md#[常驻核心]",
                chapter=None,
                reason="L0 世界底层铁律（每章必读）",
                content=core_text,
                priority=1,
                hard_constraint=True,
            )
        )

    style_path = project / "codex/style_guide.md"
    if style_path.is_file() and role in {"editor", "writer", "reviewer"}:
        candidates.append(
            ContextItem(
                tier="L0",
                source="codex/style_guide.md",
                chapter=None,
                reason="L0 作者文风规范与硬约束",
                content=read_text(style_path),
                priority=2,
                hard_constraint=True,
            )
        )

    outline_path = project / f"outline/chapter_outlines/ch{chapter:03d}.md"
    if phase == "post-outline" and outline_path.is_file():
        candidates.append(
            ContextItem(
                tier="L0",
                source=f"outline/chapter_outlines/ch{chapter:03d}.md",
                chapter=chapter,
                reason="L0 本章已确认细纲",
                content=read_text(outline_path),
                priority=3,
                hard_constraint=True,
            )
        )

    if role == "reviewer":
        rc_path = project / "codex/review_criteria.md"
        if rc_path.is_file():
            candidates.append(
                ContextItem(
                    tier="L0",
                    source="codex/review_criteria.md",
                    chapter=None,
                    reason="L0 用户自定义审查标准",
                    content=read_text(rc_path),
                    priority=4,
                    hard_constraint=True,
                )
            )
        target_ch = project / f"chapters/ch{chapter:03d}.md"
        if target_ch.is_file():
            candidates.append(
                ContextItem(
                    tier="L0",
                    source=f"chapters/ch{chapter:03d}.md",
                    chapter=chapter,
                    reason="L0 待审目标章节正文",
                    content=read_text(target_ch),
                    priority=5,
                    hard_constraint=True,
                )
            )

    # --- L1: Recent full chapters (newest first in priority) ---
    if role != "reviewer":
        for offset, (num, p) in enumerate(reversed(recent_slice)):
            candidates.append(
                ContextItem(
                    tier="L1",
                    source=p.relative_to(project).as_posix(),
                    chapter=num,
                    reason=f"L1 近期第 {num} 章完整正文（窗口最近 {recent_window} 章）",
                    content=read_text(p),
                    priority=10 + offset,
                )
            )

    # --- L2: Current arc summaries (excluding L1 to prevent duplicates), characters, active foreshadowing ---
    if role != "reviewer":
        # Current arc: up to 15 chapters immediately before L1 window
        l1_min = min(recent_nums) if recent_nums else chapter
        arc_start = max(1, l1_min - 15)
        arc_nums = [n for n in sorted(ch_summaries) if arc_start <= n < l1_min]
        if arc_nums:
            arc_text = "\n\n".join(ch_summaries[n] for n in arc_nums)
            candidates.append(
                ContextItem(
                    tier="L2",
                    source=f"codex/chapter_summaries.md#ch{arc_nums[0]:03d}-ch{arc_nums[-1]:03d}",
                    chapter=None,
                    reason=f"L2 当前剧情单元摘要（第 {arc_nums[0]}–{arc_nums[-1]} 章，已排除 L1 重复摘要）",
                    content=arc_text,
                    priority=30,
                )
            )

        foreshadow_text = filter_foreshadowing_for_role(
            read_text(project / "codex/foreshadowing.md"), role
        )
        if foreshadow_text:
            candidates.append(
                ContextItem(
                    tier="L2",
                    source="codex/foreshadowing.md",
                    chapter=None,
                    reason="L2 未回收伏笔与暗线"
                    + ("（已隐藏未公开真相）" if role == "writer" else ""),
                    content=foreshadow_text,
                    priority=31,
                )
            )

        chars_text = read_text(project / "codex/characters.md")
        if chars_text:
            # Select character blocks whose name/aliases appear in query_corpus
            char_blocks = re.split(r"(?=^##\s+)", chars_text, flags=re.M)
            matched_chars = []
            for blk in char_blocks:
                m = re.match(r"^##\s+(.+)", blk.strip())
                if not m:
                    continue
                cname = m.group(1).strip()
                if cname in query_corpus or any(
                    q in blk for q in extra_queries if len(q) >= 2
                ):
                    matched_chars.append(blk.strip())
            if matched_chars:
                candidates.append(
                    ContextItem(
                        tier="L2",
                        source="codex/characters.md",
                        chapter=None,
                        reason=f"L2 命中 {len(matched_chars)} 位相关人物动态档案",
                        content="\n\n".join(matched_chars),
                        priority=32,
                    )
                )

        km_text = read_text(project / "codex/knowledge_matrix.md")
        if km_text:
            # Redact objective truth for writer if fact is marked unrevealed/outline-only
            if role == "writer":
                safe_km_lines = []
                for ln in km_text.splitlines():
                    if "大纲真相" in ln or "仅大纲" in ln:
                        continue
                    safe_km_lines.append(ln)
                km_payload = "\n".join(safe_km_lines).strip()
            else:
                km_payload = km_text
            if km_payload:
                candidates.append(
                    ContextItem(
                        tier="L2",
                        source="codex/knowledge_matrix.md",
                        chapter=None,
                        reason="L2 人物认知矩阵与信息差边界"
                        + ("（已过滤未公开大纲真相）" if role == "writer" else ""),
                        content=km_payload,
                        priority=33,
                    )
                )

    # --- L3: Triggered Worldbook entries (alias expansion) + historical chapter exact quotes + volume rollups ---
    triggered_entries: list[tuple[WorldbookEntry, list[str]]] = []
    expanded_terms: set[str] = {q for q in extra_queries if len(q) >= 2}
    referenced_old_chapters: set[int] = set()

    for entry in wb_entries:
        matched_kws = [
            kw
            for kw in ([entry.entry_id, entry.name] + entry.keywords)
            if len(kw) >= 2 and kw in query_corpus
        ]
        if matched_kws:
            triggered_entries.append((entry, matched_kws))
            expanded_terms.add(entry.name)
            expanded_terms.update(k for k in entry.keywords if len(k) >= 2)
            referenced_old_chapters.update(parse_chapter_refs(entry.origin))

    for idx_e, (entry, matched_kws) in enumerate(triggered_entries):
        body = extract_worldbook_section(project, entry)
        referenced_old_chapters.update(parse_chapter_refs(body))
        if role == "writer" and entry.is_unrevealed:
            # Spoiler boundary only: do not leak unrevealed canon to writer
            safe_stub = (
                f"### [{entry.entry_id}] {entry.name}（禁剧透边界）\n"
                f"- 状态：{entry.status}（正文尚未揭晓，未经细纲授权严禁提前透露）"
            )
            candidates.append(
                ContextItem(
                    tier="L3",
                    source=f"{entry.rel_path}#{entry.entry_id}",
                    chapter=None,
                    reason=f"L3 世界书禁剧透边界（命中词：{', '.join(matched_kws)}）",
                    content=safe_stub,
                    priority=40 + idx_e,
                )
            )
        elif body:
            candidates.append(
                ContextItem(
                    tier="L3",
                    source=f"{entry.rel_path}#{entry.entry_id}",
                    chapter=None,
                    reason=f"L3 世界书命中（关键词/别名：{', '.join(matched_kws)}）",
                    content=body,
                    priority=40 + idx_e,
                )
            )

    # Recall exact original quotes from older chapters via expanded alias terms or explicit chapter refs
    old_ch_map = dict(older_chapters)
    recalled_chapters: set[int] = set()
    terms_list = sorted(expanded_terms, key=len, reverse=True)

    # First prioritize chapters explicitly cited by triggered worldbook entries
    ordered_old = sorted(
        older_chapters,
        key=lambda item: (0 if item[0] in referenced_old_chapters else 1, -item[0]),
    )
    recall_count = 0
    for old_num, old_path in ordered_old:
        if recall_count >= 5:
            break
        para_hits = find_matching_paragraphs(old_path, terms_list)
        if not para_hits:
            continue
        recalled_chapters.add(old_num)
        recall_count += 1
        excerpt_lines = [
            f"[原文出处：{old_path.relative_to(project).as_posix()}#L{ln}] {para}"
            for ln, para, _ in para_hits[:3]
        ]
        hit_terms = sorted({t for _, _, ts in para_hits for t in ts})
        candidates.append(
            ContextItem(
                tier="L3",
                source=old_path.relative_to(project).as_posix(),
                chapter=old_num,
                reason=f"L3 历史第 {old_num} 章原句召回（命中：{', '.join(hit_terms)}）",
                content="\n".join(excerpt_lines),
                priority=45 + recall_count,
            )
        )

    # Historical volume rollups (always compact, low priority after exact recalls)
    if vol_rollups and role != "reviewer":
        candidates.append(
            ContextItem(
                tier="L3",
                source="codex/chapter_summaries.md#卷级折叠总览",
                chapter=None,
                reason="L3 历史卷级折叠总览（旧章摘要退出必读后的压缩索引）",
                content=vol_rollups,
                priority=60,
            )
        )

    # --- Budget packing with deduplication ---
    candidates.sort(key=lambda c: c.priority)
    selected: list[dict[str, Any]] = []
    omitted: list[dict[str, Any]] = []
    hard_overflow: list[dict[str, Any]] = []
    seen_sources: set[str] = set()
    used_chars = 0
    used_bytes = 0

    for item in candidates:
        if item.source in seen_sources:
            omitted.append(
                {
                    "tier": item.tier,
                    "source": item.source,
                    "chapter": item.chapter,
                    "chars": item.chars,
                    "utf8_bytes": item.utf8_bytes,
                    "omit_reason": "duplicate_source",
                }
            )
            continue

        if used_chars + item.chars <= budget:
            seen_sources.add(item.source)
            used_chars += item.chars
            used_bytes += item.utf8_bytes
            selected.append(
                {
                    "tier": item.tier,
                    "source": item.source,
                    "chapter": item.chapter,
                    "reason": item.reason,
                    "chars": item.chars,
                    "utf8_bytes": item.utf8_bytes,
                    "content": item.content,
                }
            )
        elif item.hard_constraint:
            hard_overflow.append(
                {
                    "tier": item.tier,
                    "source": item.source,
                    "chars": item.chars,
                    "overflow_by_chars": (used_chars + item.chars) - budget,
                }
            )
            omitted.append(
                {
                    "tier": item.tier,
                    "source": item.source,
                    "chapter": item.chapter,
                    "chars": item.chars,
                    "utf8_bytes": item.utf8_bytes,
                    "omit_reason": "hard_constraint_exceeds_budget",
                }
            )
        else:
            omitted.append(
                {
                    "tier": item.tier,
                    "source": item.source,
                    "chapter": item.chapter,
                    "chars": item.chars,
                    "utf8_bytes": item.utf8_bytes,
                    "omit_reason": "budget_exceeded",
                }
            )

    return {
        "project": str(project),
        "chapter": chapter,
        "role": role,
        "phase": phase,
        "unit": "chars+utf8_bytes (no tokenizer)",
        "budget_chars": budget,
        "output_reserve_chars": cfg["output_reserve_chars"],
        "recent_window": recent_window,
        "used_chars": used_chars,
        "used_utf8_bytes": used_bytes,
        "within_budget": used_chars <= budget and len(hard_overflow) == 0,
        "hard_constraint_overflow": hard_overflow,
        "expanded_terms": terms_list,
        "selected_count": len(selected),
        "omitted_count": len(omitted),
        "selected": selected,
        "omitted": omitted,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build tiered L0-L3 context manifest for a novel chapter."
    )
    parser.add_argument("--project", required=True, help="Path to novel project directory")
    parser.add_argument("--chapter", type=int, required=True, help="Target chapter number")
    parser.add_argument(
        "--role",
        choices=["editor", "writer", "archivist", "reviewer"],
        default="editor",
    )
    parser.add_argument(
        "--phase",
        choices=["pre-outline", "post-outline"],
        default="pre-outline",
    )
    parser.add_argument(
        "--query",
        action="append",
        default=[],
        help="Additional keywords/aliases/IDs to trigger L3 recall",
    )
    parser.add_argument("--budget-chars", type=int, default=None)
    parser.add_argument("--recent-window", type=int, default=None)
    parser.add_argument("--json", action="store_true", help="Output full JSON manifest")
    args = parser.parse_args()

    result = build_context(
        project=Path(args.project).resolve(),
        chapter=args.chapter,
        role=args.role,
        phase=args.phase,
        extra_queries=args.query,
        budget_override=args.budget_chars,
        recent_window_override=args.recent_window,
    )

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"[Novel Studio Context] ch{result['chapter']:03d} | role={result['role']} | "
            f"phase={result['phase']} | used={result['used_chars']}/{result['budget_chars']} chars "
            f"({result['used_utf8_bytes']} UTF-8 bytes) | within_budget={result['within_budget']}"
        )
        print("Selected items:")
        for item in result["selected"]:
            print(
                f"  - [{item['tier']}] {item['source']} ({item['chars']} chars) :: {item['reason']}"
            )
        if result["omitted"]:
            print(f"Omitted items ({result['omitted_count']}):")
            for item in result["omitted"]:
                print(
                    f"  - [{item['tier']}] {item['source']} ({item['chars']} chars) :: {item['omit_reason']}"
                )
        if result["hard_constraint_overflow"]:
            print("WARNING: Hard constraints exceeded budget:")
            for ov in result["hard_constraint_overflow"]:
                print(f"  - {ov['source']} (overflow by {ov['overflow_by_chars']} chars)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
