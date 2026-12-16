#!/usr/bin/env python3
"""Deterministic word & character counter for Chinese/English mixed chapters.

Explicitly reports counting methodology (headings, punctuation, whitespace,
CJK characters, and ASCII/Latin words) so counts are 100% reproducible.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
LATIN_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")
PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)


def count_text(text: str, exclude_headings: bool = True) -> dict:
    lines = text.splitlines()
    body_lines = [ln for ln in lines if not (exclude_headings and ln.lstrip().startswith("#"))]
    body = "\n".join(body_lines)

    cjk_chars = len(CJK_RE.findall(body))
    latin_words = len(LATIN_WORD_RE.findall(body))
    non_whitespace_chars = len(re.sub(r"\s+", "", body))
    punctuation_chars = len(PUNCT_RE.findall(body))
    utf8_bytes = len(body.encode("utf-8"))

    # Standard mixed CJK + English word count: each CJK char = 1, each Latin/number token = 1
    mixed_word_count = cjk_chars + latin_words

    return {
        "mixed_word_count": mixed_word_count,
        "cjk_chars": cjk_chars,
        "latin_words": latin_words,
        "non_whitespace_chars": non_whitespace_chars,
        "punctuation_chars": punctuation_chars,
        "raw_chars_with_whitespace": len(body),
        "utf8_bytes": utf8_bytes,
        "methodology": {
            "headings_excluded": exclude_headings,
            "mixed_word_count_rule": "cjk_chars + latin_alphanumeric_words (excludes whitespace and punctuation)",
            "non_whitespace_rule": "all body characters excluding whitespace (includes punctuation)",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Count chapter length with explicit methodology.")
    parser.add_argument("--file", required=True, help="Path to markdown chapter file")
    parser.add_argument("--include-headings", action="store_true", help="Include # heading lines")
    args = parser.parse_args()

    p = Path(args.file).resolve()
    if not p.is_file():
        print(f"ERROR: file not found: {p}", file=sys.stderr)
        return 1
    res = count_text(p.read_text(encoding="utf-8"), exclude_headings=not args.include_headings)
    res["file"] = str(p)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
