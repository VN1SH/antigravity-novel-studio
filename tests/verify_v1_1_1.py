"""Automated static & fixture verification for Novel Studio v1.1.1 (F01-F08)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE_LEAK_RE = re.compile(
    r"Claude|Opus|Sonnet|Neon|Gemini 4|ADMIN|de_ai|AI味|AI 味|臭氧|铁锈|嘴角勾起|瞳孔|林、苏|subtly|翻案|客服|菲伦"
)


def is_blank_review_criteria(text: str) -> bool:
    """Return True if review_criteria.md is empty or only template/placeholders."""
    meaningful = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(">"):
            continue
        if re.match(r"^[-*]\s*[（(]?(请填写|请补充)", line):
            continue
        if "每条修改建议请附唯一编号" in line:
            continue
        meaningful.append(line)
    return len(meaningful) == 0


def parse_worldbook_index(worldbook_path: Path) -> list[dict[str, str]]:
    """Parse markdown index rows from codex/worldbook.md."""
    rows: list[dict[str, str]] = []
    for line in worldbook_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("|") or line.startswith("| :---") or "词条ID" in line:
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) >= 6 and re.match(r"^WB-\d+$", cols[0]):
            rows.append(
                {
                    "id": cols[0],
                    "name": cols[1],
                    "category": cols[2],
                    "keywords": cols[3],
                    "status": cols[4],
                    "file": cols[5].strip("`"),
                }
            )
    return rows


def main() -> int:
    errors: list[str] = []

    # 1. Manifest check (>= 1.1.1)
    manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    ver_parts = tuple(int(x) for x in str(manifest.get("version", "0.0.0")).split(".")[:3])
    if ver_parts < (1, 1, 1):
        errors.append(f"plugin.json version expected >= 1.1.1, got {manifest.get('version')}")

    # 2. Zero private/IP leak check
    for path in ROOT.rglob("*"):
        if path.is_dir() or ".git" in path.parts or path.name == "verify_v1_1_1.py":
            continue
        if path.suffix in {".md", ".json", ".svg", ".py", ".txt"}:
            content = path.read_text(encoding="utf-8")
            m = PRIVATE_LEAK_RE.search(content)
            if m:
                errors.append(f"Privacy/IP leak '{m.group(0)}' in {path.relative_to(ROOT)}")

    # 3. F01-F08 contract checks across docs & skills
    ch = (ROOT / "skills/novel-chapter/SKILL.md").read_text(encoding="utf-8")
    au = (ROOT / "skills/novel-audit/SKILL.md").read_text(encoding="utf-8")
    ni = (ROOT / "skills/novel-init/SKILL.md").read_text(encoding="utf-8")
    tm = (ROOT / "skills/novel-init/references/templates.md").read_text(encoding="utf-8")
    rm_zh = (ROOT / "README.md").read_text(encoding="utf-8")
    rm_en = (ROOT / "README_EN.md").read_text(encoding="utf-8")

    # F01: controlled red-pen exception + before/after/reason
    if "改前" not in ch or "改后" not in ch or "红笔亲修" not in ch:
        errors.append("F01: missing controlled red-pen logging rule in novel-chapter/SKILL.md")

    # F02: 7 stages + 6 gates aligned in CH, README.md, README_EN.md
    for label, text, marker in [
        ("CH", ch, "阶段 7：归档交付"),
        ("README.md", rm_zh, "7. 归档交付"),
        ("README_EN.md", rm_en, "7. Archive & Delivery"),
    ]:
        if marker not in text:
            errors.append(f"F02: missing '{marker}' in {label}")
        if "闸门 6" not in text and "Gate 6" not in text:
            errors.append(f"F02: missing Gate 6 in {label}")

    # F03: Mode B includes codex/characters.md + [待核实] + idempotency
    if "codex/characters.md" not in au or "[待核实]" not in au or "幂等" not in au:
        errors.append("F03: Mode B backfill in novel-audit/SKILL.md missing characters.md/[待核实]/idempotency")

    # F04: Model verification before reuse in IN, CH, AU
    for label, text in [("IN", ni), ("CH", ch), ("AU", au)]:
        if "静默沿用旧模型" not in text:
            errors.append(f"F04: missing model-mismatch guard in {label}")

    # F05: UTF-8 15KB split & relative path column in TM + fixture lookup
    if "15,360 UTF-8" not in tm or "文件位置（项目相对路径）" not in tm:
        errors.append("F05: missing UTF-8 byte threshold or relative path column in templates.md")

    legacy = ROOT / "tests/fixtures/legacy_book"
    wb_path = legacy / "codex/worldbook.md"
    wb_bytes = len(wb_path.read_bytes())
    entries = parse_worldbook_index(wb_path)
    seen_ids: set[str] = set()
    alias_hit = None
    for e in entries:
        if e["id"] in seen_ids:
            errors.append(f"F05: duplicate worldbook ID {e['id']}")
        seen_ids.add(e["id"])
        target = legacy / e["file"]
        if not target.is_file():
            errors.append(f"F05: broken worldbook path {e['file']} for {e['id']}")
        else:
            target_text = target.read_text(encoding="utf-8")
            if f"[{e['id']}]" not in target_text:
                errors.append(f"F05: entry [{e['id']}] missing inside {e['file']}")
        if "旧扣" in e["keywords"]:
            alias_hit = e
    if not alias_hit or alias_hit["id"] != "WB-023" or alias_hit["file"] != "codex/worldbook/items.md":
        errors.append(f"F05: alias lookup for '旧扣' failed: {alias_hit}")

    # F06: Archived-chapter edit impact tracking & legacy fixture downstream detection
    if "旧章改写影响标记流程" not in au or "[待复核]" not in au:
        errors.append("F06: missing archived-chapter impact tracking in novel-audit/SKILL.md")
    ch42 = (legacy / "chapters/ch042.md").read_text(encoding="utf-8")
    if "旧扣" not in ch42:
        errors.append("F06: legacy fixture ch042 missing downstream reference to '旧扣'")

    # F07: Blank review_criteria detection
    blank_rc = (ROOT / "tests/fixtures/new_book/codex/review_criteria.md").read_text(encoding="utf-8")
    if not is_blank_review_criteria(blank_rc):
        errors.append("F07: template-only review_criteria.md was not detected as blank")
    sample_valid_rc = blank_rc + "\n- 检查对话是否符合角色年龄与时代背景。\n"
    if is_blank_review_criteria(sample_valid_rc):
        errors.append("F07: valid custom review_criteria.md was falsely detected as blank")

    # F08: Re-sign-off on prose modification after archive conflict + unchanged archive rule
    if "旧的阶段 6 签发立即失效" not in ch or "已核对，无变化" not in ch:
        errors.append("F08: missing sign-off invalidation or unchanged-archive rule in novel-chapter/SKILL.md")

    if errors:
        print("VERIFICATION_FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(
        f"VERIFICATION_PASSED: v{manifest['version']} | "
        f"0 IP leaks | F01-F08 static checks OK | "
        f"worldbook={wb_bytes}B UTF-8, entries={len(entries)}, alias '旧扣'->{alias_hit['id']} ({alias_hit['file']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
