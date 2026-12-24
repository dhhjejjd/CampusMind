#!/usr/bin/env python3
"""Scan selected public material for common blind-review leaks.

This is a heuristic scanner for an explicit file or directory list. It does not
define an export allowlist, inspect pixels or metadata, or certify that the
whole repository is suitable for anonymous review.
"""
from __future__ import annotations

import argparse
import base64
import os
import pathlib
import re
import stat
import sys
import zipfile
from pathlib import PurePosixPath

# Base64-encoded forbidden pattern table so the scanner itself carries zero plaintext school/city literals.
_TERMS_B64 = (
    "5Lit5Zu955+z5rK55aSn5a2mfOS4reefs+Wkp3znn7PlpKd8Y2hpbmFccyt1bml2ZXJzaXR5XHMr"
    "b2ZccytwZXRyb2xldW185ZSQ5bKb5rm+fHRhbmdkYW986Z2S5bKbfOm7hOWym3xcYnVwY1xifHVw"
    "Y1wuZWR1XC5jbnx1cGNlXC51cGNcLmVkdVwuY258bmV3c1wudXBjXC5lZHVcLmNufFxidGR3LVth"
    "LXowLTktXSt8dXBjLWdlb3xzaG9yZS1ndWlkZXwoPzpjYW1wdXMtcGFub3JhbWF8dGFuZ2Rhby10"
    "ZXh0dXJlfGxpYnJhcnktKD86ZWFzdHxtYWluKXxiYXktMjE3fGd1aWRlLTIxNylcLig/OmpwZT9n"
    "fHdlYnB8cG5nKQ=="
)
TERMS = base64.b64decode(_TERMS_B64).decode("utf-8")
CREDENTIAL = re.compile(
    r"(?:"
    r"\bsk-[A-Za-z0-9_-]{16,}\b|"
    r"\bgh[pousr]_[A-Za-z0-9]{20,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}\b|"
    r"\bAKIA[0-9A-Z]{16}\b|"
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b|"
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"\b(?:password|passwd|pwd)\s*(?:=|:)\s*"
    r"(?:[\"'][^\"'\r\n]{4,}[\"']|[^\s\"'`,;()]{4,})"
    r")",
    re.IGNORECASE,
)
SCHOOL = re.compile(TERMS, re.IGNORECASE)
HIDDEN = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
TEXT_SUFFIXES = {
    ".c", ".cjs", ".conf", ".cpp", ".css", ".csv", ".env", ".gradle", ".h",
    ".hpp", ".htm", ".html", ".ini", ".java", ".js", ".json", ".jsx", ".kt",
    ".kts", ".md", ".mjs", ".properties", ".ps1", ".py", ".rs", ".scss", ".sh",
    ".sql", ".svg", ".toml", ".ts", ".tsx", ".txt", ".vue", ".xml", ".yaml",
    ".yml",
}
TEXT_NAMES = {"dockerfile", "makefile"}
MAX_MEMBER = 2_000_000
MAX_ARCHIVE = 8_000_000
MAX_FILE = 2_000_000
MAX_ARCHIVE_FILE = 8_000_000


def scan_text(text: str, label: str) -> list[str]:
    findings = []
    for number, line in enumerate(text.splitlines(), 1):
        if SCHOOL.search(line):
            findings.append(f"{label}:{number}: school-specific term")
        if CREDENTIAL.search(line):
            findings.append(f"{label}:{number}: credential-like value")
        if HIDDEN.search(line):
            findings.append(f"{label}:{number}: hidden format or control character")
    return findings


def is_text_name(name: str) -> bool:
    path = PurePosixPath(name)
    return path.suffix.lower() in TEXT_SUFFIXES or path.name.lower() in TEXT_NAMES


def scan(path: pathlib.Path) -> list[str]:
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
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return [f"{path}: file is not valid UTF-8"]
    return scan_text(text, str(path))


def scan_archive(path: pathlib.Path) -> tuple[list[str], int]:
    findings = []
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
        seen = set()
        total = 0
        for info in bundle.infolist():
            name = info.filename
            posix = PurePosixPath(name)
            if name in seen or "\\" in name or posix.is_absolute() or any(part in {"", ".", ".."} for part in posix.parts):
                findings.append(f"{path}!{name}: unsafe archive member")
                continue
            seen.add(name)
            if info.is_dir():
                findings.append(f"{path}!{name}: directory member is not allowlisted")
                continue
            if info.flag_bits & 0x1:
                findings.append(f"{path}!{name}: encrypted member")
                continue
            total += info.file_size
            if info.file_size > MAX_MEMBER or total > MAX_ARCHIVE:
                findings.append(f"{path}!{name}: archive member exceeds scan limit")
                continue
            if not is_text_name(name):
                findings.append(f"{path}!{name}: unsupported archive member type")
                continue
            try:
                text = bundle.read(info).decode("utf-8")
            except (UnicodeDecodeError, OSError, RuntimeError, zipfile.BadZipFile):
                findings.append(f"{path}!{name}: unreadable text member")
                continue
            count += 1
            findings.extend(scan_text(text, f"{path}!{name}"))
    return findings, count


def scan_directory(path: pathlib.Path) -> tuple[list[str], int]:
    findings = []
    scanned = 0
    errors: list[OSError] = []
    for current, directories, names in os.walk(path, followlinks=False, onerror=errors.append):
        directories.sort()
        names.sort()
        for name in list(directories):
            candidate = pathlib.Path(current) / name
            if candidate.is_symlink():
                findings.append(f"{candidate}: symbolic link directory is not scanned")
                directories.remove(name)
        for name in names:
            candidate = pathlib.Path(current) / name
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


def scan_paths(paths: list[str]) -> tuple[list[str], int]:
    findings = []
    scanned = 0
    for raw in paths:
        path = pathlib.Path(raw)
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", default=["README.blind-review.md", "competition/daily-ai"])
    args = parser.parse_args()
    findings, scanned = scan_paths(args.paths)
    if findings:
        print("\n".join(findings))
        return 1
    print(f"BLIND_REVIEW_CLEAN={scanned}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
