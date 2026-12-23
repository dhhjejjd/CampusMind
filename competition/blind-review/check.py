#!/usr/bin/env python3
"""Check selected public material for school-specific blind-review leaks."""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
import zipfile
from pathlib import PurePosixPath

TERMS = (
    r"中国石油大学|china\s+university\s+of\s+petroleum|"
    r"唐岛湾|tangdao|upc\.edu\.cn|upce\.upc\.edu\.cn|news\.upc\.edu\.cn|"
    r"\btdw-[a-z0-9-]+|(?:campus-panorama|tangdao-texture|library-(?:east|main)|"
    r"bay-217|guide-217)\.(?:jpe?g|webp|png)"
)
CREDENTIAL = re.compile(
    r"(?:sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"
)
SCHOOL = re.compile(TERMS, re.IGNORECASE)
HIDDEN = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
TEXT_SUFFIXES = {".md", ".txt", ".json", ".csv", ".html"}
MAX_MEMBER = 2_000_000
MAX_ARCHIVE = 8_000_000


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


def scan(path: pathlib.Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []
    return scan_text(text, str(path))


def scan_archive(path: pathlib.Path) -> tuple[list[str], int]:
    findings = []
    count = 0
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
            if pathlib.PurePosixPath(name).suffix.lower() not in TEXT_SUFFIXES:
                findings.append(f"{path}!{name}: unsupported binary member")
                continue
            try:
                text = bundle.read(info).decode("utf-8")
            except (UnicodeDecodeError, OSError, RuntimeError, zipfile.BadZipFile):
                findings.append(f"{path}!{name}: unreadable text member")
                continue
            count += 1
            findings.extend(scan_text(text, f"{path}!{name}"))
    return findings, count


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*", default=["README.blind-review.md", "competition/daily-ai"])
    args = parser.parse_args()
    files = []
    findings = []
    scanned = 0
    for raw in args.paths:
        path = pathlib.Path(raw)
        if path.is_dir():
            for candidate in path.rglob("*"):
                if not candidate.is_file():
                    continue
                if candidate.suffix.lower() == ".zip":
                    archive_findings, count = scan_archive(candidate)
                    findings.extend(archive_findings)
                    scanned += count
                elif candidate.suffix.lower() in TEXT_SUFFIXES:
                    files.append(candidate)
        elif path.is_file() and path.suffix.lower() == ".zip":
            archive_findings, count = scan_archive(path)
            findings.extend(archive_findings)
            scanned += count
        elif path.is_file():
            files.append(path)
    for path in files:
        scanned += 1
        findings.extend(scan(path))
    if findings:
        print("\n".join(findings))
        return 1
    print(f"BLIND_REVIEW_CLEAN={scanned}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
