#!/usr/bin/env python3
"""Fail-closed scanner for selected source and competition material."""
from __future__ import annotations

import argparse
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import zipfile

SCAN_ROOTS = ("src", "ui", "ai-service", "android", "competition", "docs")
DEFAULT_PATHS = ("README.blind-review.md", "competition/daily-ai")
TEXT_SUFFIXES = {
    ".java", ".kt", ".kts", ".gradle", ".py", ".ts", ".tsx", ".vue", ".js", ".jsx",
    ".mjs", ".cjs", ".css", ".html", ".htm", ".xml", ".json", ".jsonl", ".geojson",
    ".yaml", ".yml", ".md", ".txt", ".csv", ".tsv", ".sql", ".properties", ".conf",
    ".ini", ".env", ".ps1", ".sh", ".cmd", ".jsp", ".svg", ".toml", ".cfg",
    ".lock", ".gitignore", ".dockerignore", ".editorconfig",
}
TEXT_NAMES = {"dockerfile", "makefile", "procfile", "jenkinsfile"}
SKIP_DIRS = {".git", ".venv", "node_modules", "target", "__pycache__"}
SCHOOL = re.compile(
    r"中国\s*石油\s*大学|中石大|石大|china\s+university\s+of\s+petroleum|"
    r"唐\s*岛\s*湾|tang\s*[-_]?\s*dao|青岛|黄岛|shore-guide|upc-geo|"
    r"\btdw-[a-z0-9-]+|"
    r"(?:campus-panorama|tangdao-texture|library-(?:east|main)|bay-217|guide-217)\.(?:jpe?g|webp|png)|"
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
    r"(?<![@:A-Za-z0-9_-])(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?token|auth[_-]?token|"
    r"client[_-]?secret)\b\s*[:=]\s*(?:[\"'][^\"'${}\s<>]{6,}[\"']|"
    r"(?![$<{.\"'+-])(?=[A-Za-z0-9_~+/-]{6,}(?:\s|$|[,;]))"
    r"(?=[A-Za-z0-9_~+/-]*[0-9_~+/-])[A-Za-z0-9_~+/-]{6,})",
    re.IGNORECASE,
)
HIDDEN = re.compile(
    r"[\u200b\u200c\u200e\u200f\u202a-\u202e\u2060-\u206f\ufeff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
)
MAX_FILE = 2_000_000
MAX_MEMBER = 2_000_000
MAX_ARCHIVE = 8_000_000
MAX_ARCHIVE_FILE = 8_000_000


def scan_text(text: str, label: str) -> list[str]:
    findings: list[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        if SCHOOL.search(line):
            findings.append(f"{label}:{number}: school-specific term")
        if CREDENTIAL.search(line):
            findings.append(f"{label}:{number}: credential-like value")
        hidden = bool(HIDDEN.search(line))
        if not hidden:
            for index, character in enumerate(line):
                if character != "\u200d":
                    continue
                before = ord(line[index - 1]) if index else 0
                after = ord(line[index + 1]) if index + 1 < len(line) else 0
                if not (0x1F000 <= before <= 0x1FAFF and 0x1F000 <= after <= 0x1FAFF):
                    hidden = True
                    break
        if hidden:
            findings.append(f"{label}:{number}: hidden format or control character")
    return findings


def is_text_name(name: str) -> bool:
    path = PurePosixPath(name)
    return path.suffix.lower() in TEXT_SUFFIXES or path.name.lower() in TEXT_NAMES


def scan(path: Path) -> list[str]:
    display = path.as_posix()
    try:
        display = path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        pass
    try:
        info = path.lstat()
    except OSError:
        return [f"{path}: path is missing or unreadable"]
    if stat.S_ISLNK(info.st_mode):
        return [f"{path}: symbolic links are not scanned"]
    if not stat.S_ISREG(info.st_mode):
        return [f"{path}: not a regular file"]
    if info.st_size > MAX_FILE:
        return [f"{path}: file exceeds scan limit"]
    try:
        data = path.read_bytes()
    except OSError:
        return [f"{path}: file is unreadable"]
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [f"{path}: file is not valid UTF-8"]
    findings: list[str] = []
    if SCHOOL.search(display):
        findings.append(f"{display}:0: school-specific path")
    if CREDENTIAL.search(display):
        findings.append(f"{display}:0: credential-like path")
    findings.extend(scan_text(text, display))
    return findings


def scan_archive(path: Path) -> tuple[list[str], int]:
    findings: list[str] = []
    count = 0
    try:
        info = path.lstat()
    except OSError:
        return [f"{path}: archive is missing or unreadable"], 0
    if stat.S_ISLNK(info.st_mode):
        return [f"{path}: symbolic link archive is not scanned"], 0
    if not stat.S_ISREG(info.st_mode):
        return [f"{path}: archive is not a regular file"], 0
    if info.st_size > MAX_ARCHIVE_FILE:
        return [f"{path}: archive file exceeds scan limit"], 0
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile):
        return [f"{path}: unreadable archive"], 0
    with archive as bundle:
        if bundle.comment:
            findings.append(f"{path}: archive comment")
        seen: set[str] = set()
        total = 0
        for member in bundle.infolist():
            name = member.filename
            posix = PurePosixPath(name)
            if (
                name in seen
                or "\\" in name
                or posix.is_absolute()
                or any(part in {"", ".", ".."} for part in posix.parts)
            ):
                findings.append(f"{path}!{name}: unsafe archive member")
                continue
            seen.add(name)
            if member.is_dir():
                findings.append(f"{path}!{name}: directory member is not allowlisted")
                continue
            if member.flag_bits & 0x1:
                findings.append(f"{path}!{name}: encrypted member")
                continue
            total += member.file_size
            if member.file_size > MAX_MEMBER or total > MAX_ARCHIVE:
                findings.append(f"{path}!{name}: archive member exceeds scan limit")
                continue
            if not is_text_name(name):
                findings.append(f"{path}!{name}: unsupported archive member type")
                continue
            try:
                text = bundle.read(member).decode("utf-8")
            except (UnicodeDecodeError, OSError, RuntimeError, zipfile.BadZipFile):
                findings.append(f"{path}!{name}: unreadable text member")
                continue
            count += 1
            findings.extend(scan_text(text, f"{path}!{name}"))
    return findings, count


def scan_directory(path: Path) -> tuple[list[str], int]:
    findings: list[str] = []
    scanned = 0
    errors: list[OSError] = []
    for current, directories, names in os.walk(path, followlinks=False, onerror=errors.append):
        directories[:] = sorted(name for name in directories if name not in SKIP_DIRS)
        names.sort()
        for name in list(directories):
            candidate = Path(current) / name
            if candidate.is_symlink():
                findings.append(f"{candidate}: symbolic link directory is not scanned")
                directories.remove(name)
        for name in names:
            candidate = Path(current) / name
            if candidate.suffix.lower() == ".zip":
                archive_findings, count = scan_archive(candidate)
                findings.extend(archive_findings)
                scanned += count
            elif is_text_name(name):
                findings.extend(scan(candidate))
                scanned += 1
            else:
                findings.append(f"{candidate}: unsupported file type")
    for error in errors:
        label = error.filename or str(path)
        findings.append(f"{label}: directory could not be traversed")
    return findings, scanned


def scan_paths(paths: list[str | Path]) -> tuple[list[str], int]:
    findings: list[str] = []
    scanned = 0
    for raw in paths:
        path = Path(raw)
        try:
            info = path.lstat()
        except OSError:
            findings.append(f"{path}: path is missing or unreadable")
            continue
        if stat.S_ISLNK(info.st_mode):
            findings.append(f"{path}: symbolic links are not scanned")
        elif stat.S_ISDIR(info.st_mode):
            directory_findings, count = scan_directory(path)
            findings.extend(directory_findings)
            scanned += count
        elif stat.S_ISREG(info.st_mode) and path.suffix.lower() == ".zip":
            archive_findings, count = scan_archive(path)
            findings.extend(archive_findings)
            scanned += count
        elif stat.S_ISREG(info.st_mode) and is_text_name(path.name):
            findings.extend(scan(path))
            scanned += 1
        elif stat.S_ISREG(info.st_mode):
            findings.append(f"{path}: unsupported file type")
        else:
            findings.append(f"{path}: unsupported filesystem object")
    if scanned == 0 and not findings:
        findings.append("no scanable files were found")
    return findings, scanned


def findings(paths: list[str | Path]) -> list[str]:
    return scan_paths(paths)[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", default=list(DEFAULT_PATHS))
    parser.add_argument("--all-text", action="store_true", help="scan every text file under source roots; binary media is rejected")
    args = parser.parse_args()
    found, scanned = scan_paths(list(SCAN_ROOTS) + ["README.blind-review.md"] if args.all_text else args.paths)
    if found:
        print("\n".join(found))
        return 1
    print(f"BLIND_REVIEW_CLEAN={scanned}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
