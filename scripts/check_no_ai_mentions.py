#!/usr/bin/env python3
"""Fail commit when banned assistant/tool names appear in tracked text files."""

from __future__ import annotations

import re
import sys
from pathlib import Path

BANNED_TERMS = (
    "claude",
    "chatgpt",
    "codex",
    "gemini",
    "copilot",
)

PATTERN = re.compile(r"\\b(" + "|".join(BANNED_TERMS) + r")\\b", re.IGNORECASE)


def should_check(path: Path) -> bool:
    if not path.exists() or not path.is_file():
        return False
    # Skip this checker file so term definitions don't self-trigger.
    if path.as_posix() == "scripts/check_no_ai_mentions.py":
        return False
    return True


def find_matches(path: Path) -> list[tuple[int, str, str]]:
    matches: list[tuple[int, str, str]] = []
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return matches

    for line_no, line in enumerate(text.splitlines(), start=1):
        match = PATTERN.search(line)
        if match:
            matches.append((line_no, match.group(0), line.strip()))

    return matches


def main(argv: list[str]) -> int:
    failures: list[tuple[Path, int, str, str]] = []

    for file_arg in argv[1:]:
        path = Path(file_arg)
        if not should_check(path):
            continue
        for line_no, term, line in find_matches(path):
            failures.append((path, line_no, term, line))

    if not failures:
        return 0

    print("Blocked: banned assistant/tool term found:")
    for path, line_no, term, line in failures:
        print(f"  {path}:{line_no} uses '{term}': {line}")

    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
