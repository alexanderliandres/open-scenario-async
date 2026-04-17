#!/usr/bin/env python3
"""Remove all logger.debug(...) lines from Python source files."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEBUG_PATTERN = re.compile(r"^[^\S\n]*logger\.debug\(.*\)\s*\n?", re.MULTILINE)


def process_file(path: Path, dry_run: bool) -> int:
    original = path.read_text(encoding="utf-8")
    cleaned, count = DEBUG_PATTERN.subn("", original)
    if count == 0:
        return 0
    if dry_run:
        print(f"  [dry-run] {path.relative_to(ROOT)}  ({count} line{'s' if count > 1 else ''})")
    else:
        path.write_text(cleaned, encoding="utf-8")
        print(f"  {path.relative_to(ROOT)}  ({count} line{'s' if count > 1 else ''} removed)")
    return count


def main():
    dry_run = "--dry-run" in sys.argv
    if dry_run:
        print("Dry run — no files will be modified.\n")

    total_files = 0
    total_lines = 0

    for py_file in sorted(ROOT.rglob("*.py")):
        # Skip this script itself and hidden directories
        if py_file.is_relative_to(ROOT / ".scripts"):
            continue
        count = process_file(py_file, dry_run)
        if count:
            total_files += 1
            total_lines += count

    print(f"\n{'Would remove' if dry_run else 'Removed'} {total_lines} debug log line{'s' if total_lines != 1 else ''} across {total_files} file{'s' if total_files != 1 else ''}.")


if __name__ == "__main__":
    main()
