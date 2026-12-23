#!/usr/bin/env python3
"""Check selected public material for school-specific blind-review leaks."""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

TERMS = (
    r"中国石油大学|china\s+university\s+of\s+petroleum|"
    r"唐岛湾|tangdao|upc\.edu\.cn|upce\.upc\.edu\.cn|news\.upc\.edu\.cn"
)
CREDENTIAL = re.compile(
    r"(?:sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"
)
SCHOOL = re.compile(TERMS, re.IGNORECASE)


def scan(path: pathlib.Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []
    findings = []
    for number, line in enumerate(text.splitlines(), 1):
        if SCHOOL.search(line):
            findings.append(f"{path}:{number}: school-specific term")
        if CREDENTIAL.search(line):
            findings.append(f"{path}:{number}: credential-like value")
    return findings


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*", default=["README.blind-review.md", "competition/daily-ai"])
    args = parser.parse_args()
    files = []
    for raw in args.paths:
        path = pathlib.Path(raw)
        if path.is_dir():
            files.extend(p for p in path.rglob("*") if p.is_file() and p.suffix in {".md", ".txt", ".json", ".csv", ".html"})
        elif path.is_file():
            files.append(path)
    findings = [item for path in files for item in scan(path)]
    if findings:
        print("\n".join(findings))
        return 1
    print(f"BLIND_REVIEW_CLEAN={len(files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
