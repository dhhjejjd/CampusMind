#!/usr/bin/env python3
"""Scan selected source and competition material for blind-review leaks."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

DEFAULT_PATHS = (
    "README.blind-review.md", "src", "ui", "ai-service", "android",
    "competition", "docs",
)
TEXT_SUFFIXES = {
    ".java", ".kt", ".kts", ".gradle", ".py", ".ts", ".tsx", ".vue", ".js", ".jsx",
    ".mjs", ".cjs", ".css", ".html", ".htm", ".xml", ".json", ".jsonl", ".geojson",
    ".yaml", ".yml", ".md", ".txt", ".csv", ".tsv", ".sql", ".properties", ".conf",
    ".ini", ".env", ".ps1", ".sh", ".cmd", ".jsp", ".svg", ".toml", ".cfg",
    ".lock", ".gitignore", ".dockerignore", ".editorconfig",
}
TEXT_NAMES = {"Dockerfile", "Makefile", "Procfile", "Jenkinsfile"}
SKIP_DIRS = {
    ".git", ".venv", "node_modules", "target", "__pycache__",
}
SCHOOL = re.compile(
    r"中国\s*石油\s*大学|中石大|石大|china\s+university\s+of\s+petroleum|"
    r"唐\s*岛\s*湾|tang\s*[-_]?\s*dao|青岛|黄岛|"
    r"(?<![A-Za-z])UPC(?![A-Za-z])|upc\.edu\.cn|upce\.upc\.edu\.cn|news\.upc\.edu\.cn",
    re.IGNORECASE,
)
CREDENTIAL = re.compile(
    r"sk-[A-Za-z0-9_-]{16,}|"
    r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{12,})|"
    r"AKIA[0-9A-Z]{16}|"
    r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}|"
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"https?://[^/\s:@]+:[^/\s@]+@|"
    r"\bBearer\s+[A-Za-z0-9._~-]{16,}|"
    r"(?<![@:A-Za-z0-9-])(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?token|auth[_-]?token|"
    r"client[_-]?secret)\b\s*[:=]\s*(?:[\"'][^\"'${}\s<>]{6,}[\"']|"
    r"(?![$<{.\"'+-])(?=[A-Za-z0-9_~+/-]{6,}(?:\s|$|[,;]))"
    r"(?=[A-Za-z0-9_~+/-]*[0-9_~+/-])[A-Za-z0-9_~+/-]{6,})",
    re.IGNORECASE,
)


def selected_files(paths: list[Path]) -> list[Path]:
    files: dict[str, Path] = {}
    for path in paths:
        if path.is_dir():
            for item in path.rglob("*"):
                if not item.is_file() or item.is_symlink():
                    continue
                relative = item.relative_to(path)
                if any(part in SKIP_DIRS for part in relative.parts):
                    continue
                if item.suffix.lower() in TEXT_SUFFIXES or item.name in TEXT_NAMES:
                    files[item.resolve().as_posix()] = item
        elif path.is_file() and not path.is_symlink():
            files[path.resolve().as_posix()] = path
    return [files[key] for key in sorted(files)]


def scan(path: Path) -> list[str]:
    findings: list[str] = []
    display = path.as_posix()
    try:
        display = path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        pass
    if SCHOOL.search(display):
        findings.append(f"{display}:0: school-specific path")
    if CREDENTIAL.search(display):
        findings.append(f"{display}:0: credential-like path")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, OSError):
        findings.append(f"{display}:0: selected text is unreadable")
        return findings
    for number, line in enumerate(text.splitlines(), 1):
        if SCHOOL.search(line):
            findings.append(f"{display}:{number}: school-specific term")
        if CREDENTIAL.search(line):
            findings.append(f"{display}:{number}: credential-like value")
    return findings


def findings(paths: list[Path]) -> list[str]:
    return [item for path in selected_files(paths) for item in scan(path)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*", default=list(DEFAULT_PATHS))
    args = parser.parse_args()
    paths = [Path(raw) for raw in args.paths]
    files = selected_files(paths)
    found = [item for path in files for item in scan(path)]
    if found:
        print("\n".join(found))
        return 1
    print(f"BLIND_REVIEW_CLEAN={len(files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
