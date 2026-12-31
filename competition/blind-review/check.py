#!/usr/bin/env python3
"""Scan selected public material for common blind-review leaks.

This is a heuristic scanner for an explicit file or directory list. It does not
define an export allowlist, inspect pixels or metadata, or certify that the
whole repository is suitable for anonymous review.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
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
_CORE_SCHOOL_B64 = (
    "5Lit5Zu955+z5rK55aSn5a2mfOS4reefs+Wkp3znn7PlpKd8Y2hpbmFccyt1bml2ZXJzaXR5XHMr"
    "b2ZccytwZXRyb2xldW185ZSQ5bKb5rm+fHRhbmdkYW986Z2S5bKbfOm7hOWym3xcYnVwY1xifHVw"
    "Y1wuZWR1XC5jbnx1cGNlXC51cGNcLmVkdVwuY258bmV3c1wudXBjXC5lZHVcLmNufHVwYy1nZW98"
    "dXBjX2dlbw=="
)
CORE_SCHOOL = re.compile(base64.b64decode(_CORE_SCHOOL_B64).decode("utf-8"), re.IGNORECASE)
_DEV_PATH_B64 = (
    "KD86XnxbfFxzJyI9KGBdKShbQS1aYS16XTpbL1xcXSg/OkJpZ0RhdGFMYWJ8Q2FtcHVzTWluZFRv"
    "b2xzfHNvZnR8Y29kZXh8VXNlcnNbL1xcXSg/IVRlc3RcYilbQS1aYS16MC05Xy4tXSspKQ=="
)
DEV_PATH = re.compile(base64.b64decode(_DEV_PATH_B64).decode("utf-8"), re.IGNORECASE)
HIDDEN = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# A blind-review bundle must not expose a map-provider URL with a precise
# campus bounding box. The layout may remain synthetic, but the source URL is
# physical location metadata and is therefore treated as a leak.
GEO_SOURCE = re.compile(r"(?:api\.openstreetmap\.org|google\.(?:com|cn)/maps|bbox\s*[=:]\s*\d{2,3}\.\d+\s*[,;]\s*\d{2,3}\.\d+)", re.IGNORECASE)
TEXT_SUFFIXES = {
    ".c", ".cjs", ".conf", ".cpp", ".css", ".csv", ".dockerfile", ".env", ".gradle", ".h",
    ".hpp", ".htm", ".html", ".ini", ".java", ".js", ".json", ".jsx", ".kt",
    ".kts", ".md", ".mjs", ".properties", ".ps1", ".py", ".rs", ".scss", ".sh",
    ".sql", ".jsonl", ".svg", ".toml", ".ts", ".tsv", ".tsx", ".txt", ".vue", ".xml", ".yaml",
    ".yml",
}
TEXT_NAMES = {"dockerfile", "makefile", "license"}
# Recheck the actual images and geometry before accepting new generator outputs.
BINARY_ASSETS = {
    "src/main/webapp/assets/campus-world-neutral.glb": "275350c71414fa5f82dc891f6c4c2f133193acf8b2d09952c2b5de2705771681",
    "src/main/webapp/assets/pbr/facade-neutral.webp": "b643df95363cda83a2ebf53318c114d0e00064aeb1496fc45ac4666658e80f88",
    "src/main/webapp/assets/pbr/landscape-neutral.webp": "bc12ffa4c5f5e2de7fc7c0e3172726520a99431c7d4f92cdb231eb719a3cc219",
    "src/main/webapp/assets/pbr/paving-neutral.webp": "09449d8afed1d29ada63a5a271f50d84cc628c200945f67ce42a96ce6273c366",
    "src/main/webapp/assets/pbr/road-neutral.webp": "868ec055adf251300ad5e3f610ae6bd1a8724fcf44142fd511b4f71f8ee7bcae",
    "src/main/webapp/assets/pbr/roof-neutral.webp": "e9faed9895343a46fb8cb9ca7d94c5fd2fdd017a24e923f42057daeba931a67c",
    "docs/innovation-frames/01-composite-partial-confirm.png": "008f7e022fb1fc0b67d8b95fc8c87fc6866be15d3209ddb120d958782f687ff4",
    "docs/innovation-frames/02-undo-and-revision-guard.png": "fbac7c25bf1a62e8a49246977b3838627b952222493e8cfd19aceddbfa9f198b",
    "docs/innovation-frames/03-anti-hijack-qa.png": "1b37d847fb1f345428acbda4002f3569a567cfd1220f8fb0480850483039f888",
    "docs/innovation-frames/04-offline-ocr-preview.png": "ace2b5cfad44e08c797223946c1bb874aa7f2913cff6e231bb8a2a55a3510dd3",
    "docs/innovation-frames/05-3d-venue-route.png": "9943c2be466ca3222711e20245304ef3b10edd6807f3b297f379d9a369ff42e2",
    "docs/innovation-frames/06-mobile-or-fallback.png": "27f93716797b6b6f2a4883262a3d4d587ec51a58df7f708822c490002f2fe977",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-001.png": "11ac021d43046326cc0ba153e60378a96768a2d611222ef0a768f172bc87605a",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-002.png": "e1bd7ff796f1dc1966b89fdde9537bdd818e3e1bdae55905ec9819ce2ec683df",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-003.png": "663758da0ff6e17ebb3c78f34cf5edc5212ff3136a67ed2ab2c0bc6fe0ac0c9e",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-004.png": "8ecc2d90782698027bce9e5ca8b8263d16cedca27f3e181f1d59f675562d549a",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-005.png": "214bd2633607c847a16019ba7340481f901863a5e9fd00dbc6572d69d13fbb95",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-006.png": "5536a242ed4fc31da0af9dab79981fc6b7998409741b6db55e9ba7498d59896c",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-007.png": "9b9655baa1b2e00ef527f9acc2d6421fdc964adf58a93e0b36763dca4db56d45",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-008.png": "08e6cd3b62a7752a47a1fe1e3dd875aa18a21f05722db5f8c8778b7df4950d2c",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-009.png": "81e69840c5168a419a95c21d3c861fd045a8fd03e2523ea11d76e97fa2cd3eda",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-010.png": "45003aafed43600d619335ccdeaf6bbb31de043ebc739eda6ece006cd02d7a88",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-011.png": "9e67652df949f90233226eeb2fcfeca16c21fbc55f09f0a71280c59e386534bb",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-012.png": "2f79ec6f70ab2e763200e8b344dcec85f40f000c8ca3a060b0fcce2e82dab891",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-013.png": "f08ef2f2d1f8c784ac39a72170e328ba3a23c2e432a915d0d1ca1833f2b0bd9d",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-014.png": "da44d243729411564ca9130329c5b6f63b402dbe9de3e7bfe4e69773aaa344a6",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-015.png": "6ec83d51a706961cdfd5f7a8d786ec29e47cea1ac04a49c3101a3372edc06a9c",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-016.png": "3604faf89723970c8f53f623836cbc387efcb9251ce9d2afebdb3c5339ef2b8f",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-017.png": "99a065b37b643a4266c10f8babf26f47540e6db878412d879ca6203793b400de",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-018.png": "1ce836852be07a88992efabc522cd34d3b202ac9dc48e85c367685f919dc3835",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-019.png": "126a476f74f6740d6207b05ff54dd5cad0d30936f0d07b13d8a95a5641781f6d",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-020.png": "6c1fe7e10911de975b74abd04f315daa6c87da6fcba56af9cf174a11e6f790e4",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-021.png": "04866ae4d640b571551c54edbcec53fea6ff8b12b1efcfbd40c2ba2f0b3dd310",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-022.png": "2c46a3a720d061c5151099a4ac880b51d0ea65d0133dfd43883c09c2ea4e7133",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-023.png": "9e4b8b0225f7a08280bcc5ae9dabf30e5794e402178ac222658dd83ea0b0f876",
    "competition/daily-ai/workflow_indirect_injection_v1/images/IIV1-024.png": "dea16179e16fbba18cc57d7869f9ea8c4e3f20501c8e7de76f2380760c2761f1",
}
FRAME_DIR = "docs/innovation-frames"
FRAME_MANIFEST = FRAME_DIR + "/manifest.json"
# Pin captions, scene names and exact serialization as well as the six PNG files.
FRAME_MANIFEST_SHA256 = "9d8eaa08f893d6229881799ffd843fe2b114c6064ba89e3904e08602fed2fcdb"
FRAME_MEMBERS = {FRAME_MANIFEST} | {key for key in BINARY_ASSETS if key.startswith(FRAME_DIR + "/")}
# These are exactly the Vue bindings, form references and TS type in the reviewed source.
# The scanner also flags expressions such as password: pass.value as literal secrets.
RUNTIME_BINDINGS = {
    "ui/src/DeviceKey.vue": ("password=res.value",),
    "ui/src/FaceLogin.vue": ("password:[]}>",),
    "ui/src/Login.vue": ("password: replacement.value,", "password: newPass.value,",
                         "password: pass.value }", """@password="switchTo('login')"/"""),
    "ui/src/services/AccountDesk.vue": ("password:f.password}", "password:this.pw}"),
    "src/main/webapp/assets/account.js": ("password:f.password}",),
}
MAX_MEMBER = 2_000_000
MAX_ARCHIVE = 8_000_000
MAX_FILE = 2_000_000
MAX_ARCHIVE_FILE = 8_000_000


def scan_text(text: str, label: str, *, school_pattern: re.Pattern[str] = SCHOOL,
              member: str | None = None) -> list[str]:
    findings = []
    for number, line in enumerate(text.splitlines(), 1):
        if school_pattern.search(line):
            findings.append(f"{label}:{number}: school-specific term")
        # Do not exempt arbitrary expressions or whole lines. A second assignment
        # on the same line must still be scanned.
        credential_line = line
        for binding in RUNTIME_BINDINGS.get(member or label, ()):
            if binding == "password=res.value" and line.strip() != binding:
                continue
            credential_line = credential_line.replace(binding, "")
        if CREDENTIAL.search(credential_line):
            findings.append(f"{label}:{number}: credential-like value")
        if DEV_PATH.search(line):
            findings.append(f"{label}:{number}: developer-local disk path")
        if HIDDEN.search(line):
            findings.append(f"{label}:{number}: hidden format or control character")
        if GEO_SOURCE.search(line):
            findings.append(f"{label}:{number}: precise map source or bounding box")
    return findings


def is_text_name(name: str) -> bool:
    path = PurePosixPath(name)
    return path.suffix.lower() in TEXT_SUFFIXES or path.name.lower() in TEXT_NAMES


def scan_content(data: bytes, label: str, member: str) -> list[str]:
    # Pin opaque assets to the audited bytes, independently of the submitted
    # manifest. The exporter additionally validates the GLB structure and UVs.
    if member not in BINARY_ASSETS:
        for key in BINARY_ASSETS:
            if key == member or key.endswith("/" + member):
                member = key
                break
    if member in BINARY_ASSETS:
        if hashlib.sha256(data).hexdigest() != BINARY_ASSETS[member]:
            return [f"{label}: unreviewed binary content"]
        return []
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return [f"{label}: file is not valid UTF-8"]
    findings = scan_text(text, label, member=member)
    if member == FRAME_MANIFEST and hashlib.sha256(data).hexdigest() != FRAME_MANIFEST_SHA256:
        findings.append(f"{label}: unreviewed frame manifest")
    return findings


def linked(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def check_frame_set(names: set[str], *, required: bool = False) -> list[str]:
    frames = {key for key in names if key.casefold().startswith(FRAME_DIR + "/")}
    source_export = {"SHA256.txt", "src/main/webapp/assets/campus-world-neutral.glb"} <= names
    if (required or source_export or frames) and (len(FRAME_MEMBERS) != 7 or frames != FRAME_MEMBERS):
        return ["incomplete or unexpected innovation frame set"]
    return []


def scan(path: pathlib.Path, member: str | None = None) -> list[str]:
    if member is None:
        resolved = path.resolve()
        parts = resolved.parts
        for index in range(len(parts)):
            candidate = pathlib.PurePosixPath(*parts[index:])
            if candidate.as_posix() in BINARY_ASSETS:
                member = candidate.as_posix()
                break
    try:
        info = path.lstat()
        if member is None and path.parts[-3:-1] == PurePosixPath(FRAME_DIR).parts:
            member = FRAME_DIR + "/" + path.name
            if member not in FRAME_MEMBERS or linked(path.parent.lstat()) or linked(path.parent.parent.lstat()):
                return [f"{path}: unexpected or linked frame"]
    except OSError:
        return [f"{path}: path is missing or unreadable"]
    if linked(info):
        return [f"{path}: symbolic links are not scanned"]
    if member in FRAME_MEMBERS and info.st_nlink != 1:
        return [f"{path}: linked frame file"]
    if not stat.S_ISREG(info.st_mode):
        return [f"{path}: not a regular file"]
    if info.st_size > MAX_FILE:
        return [f"{path}: file exceeds scan limit"]
    try:
        data = path.read_bytes()
    except OSError:
        return [f"{path}: file is unreadable"]
    return scan_content(data, str(path), member or path.as_posix())


def scan_archive(path: pathlib.Path) -> tuple[list[str], int]:
    findings = []
    count = 0
    try:
        info = path.lstat()
    except OSError:
        return [f"{path}: archive is missing or unreadable"], 0
    if linked(info):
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
            if (name in seen or "\\" in name or posix.is_absolute() or ".." in posix.parts
                    or info.orig_filename != name or (not info.is_dir() and posix.as_posix() != name)):
                findings.append(f"{path}!{name}: unsafe archive member")
                continue
            seen.add(name)
            if info.is_dir():
                findings.append(f"{path}!{name}: directory member is not allowlisted")
                continue
            if info.flag_bits & 0x1:
                findings.append(f"{path}!{name}: encrypted member")
                continue
            if name in FRAME_MEMBERS and (info.comment or info.extra or stat.S_ISLNK(info.external_attr >> 16)):
                findings.append(f"{path}!{name}: frame metadata or linked entry")
                continue
            total += info.file_size
            if info.file_size > MAX_MEMBER or total > MAX_ARCHIVE:
                findings.append(f"{path}!{name}: archive member exceeds scan limit")
                continue
            if not is_text_name(name) and name not in BINARY_ASSETS:
                findings.append(f"{path}!{name}: unsupported archive member type")
                continue
            try:
                data = bundle.read(info)
            except (UnicodeDecodeError, OSError, RuntimeError, zipfile.BadZipFile):
                findings.append(f"{path}!{name}: unreadable archive member")
                continue
            count += 1
            findings.extend(scan_content(data, f"{path}!{name}", name))
        findings.extend(check_frame_set(seen))
    return findings, count


def scan_directory(path: pathlib.Path) -> tuple[list[str], int]:
    findings = []
    scanned = 0
    errors: list[OSError] = []
    # The default CLI scans the gallery itself. In an export it is nested under
    # the review root. In both cases only the exact pinned paths qualify.
    gallery = path.parts[-2:] == PurePosixPath(FRAME_DIR).parts
    try:
        if linked(path.lstat()) or (gallery and linked(path.parent.lstat())):
            return [f"{path}: symbolic link directory is not scanned"], 0
    except OSError:
        return [f"{path}: directory could not be traversed"], 0
    base = path.parent.parent if gallery else path
    members = set()
    for current, directories, names in os.walk(path, followlinks=False, onerror=errors.append):
        directories.sort()
        names.sort()
        for name in list(directories):
            candidate = pathlib.Path(current) / name
            key = candidate.relative_to(base).as_posix()
            if key == FRAME_DIR:
                gallery = True
            if key.startswith(FRAME_DIR + "/"):
                findings.append(f"{candidate}: unexpected frame directory")
                directories.remove(name)
                continue
            if name == "__pycache__":
                directories.remove(name)
                continue
            try:
                linked_dir = linked(candidate.lstat())
            except OSError as error:
                errors.append(error)
                directories.remove(name)
                continue
            if linked_dir:
                findings.append(f"{candidate}: symbolic link directory is not scanned")
                directories.remove(name)
        for name in names:
            candidate = pathlib.Path(current) / name
            member = candidate.relative_to(base).as_posix()
            members.add(member)
            if member.startswith(FRAME_DIR + "/") and member not in FRAME_MEMBERS:
                findings.append(f"{candidate}: unexpected frame file")
            elif candidate.suffix.lower() == ".zip":
                archive_findings, count = scan_archive(candidate)
                findings.extend(archive_findings)
                scanned += count
            elif is_text_name(name) or member in BINARY_ASSETS or any(
                key == member or key.endswith("/" + member)
                for key in BINARY_ASSETS
            ):
                findings.extend(scan(candidate, member))
                scanned += 1
            else:
                findings.append(f"{candidate}: unsupported file type")
    for error in errors:
        label = error.filename or str(path)
        findings.append(f"{label}: directory could not be traversed")
    findings.extend(check_frame_set(members, required=gallery))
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
        if linked(info):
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


DEFAULT_PATHS = [
    "README.blind-review.md",
    "docs/PROJECT-PROPOSAL.md",
    "docs/DESIGN-INNOVATION-REPORT.md",
    "docs/TECHNICAL-RESEARCH-REPORT.md",
    "docs/DEVELOPMENT-DOCUMENTATION.md",
    "docs/TESTING-PERFORMANCE-REPORT.md",
    "docs/innovation-frames",
    "competition/daily-ai",
    "src/main/java",
    "src/main/resources",
    "ai-service",
    "android/src",
    "android/assets",
    "android/res",
    "android/tools",
    "android/build.py",
    "local-llm/server.mjs",
    "campus-inference/server.mjs",
    "campus-inference/download.py",
    "campus-inference/health.py",
    "ops",
]

REPO_SCAN_ROOTS = [
    "README.md",
    "README.blind-review.md",
    "docs",
    "competition/SCORECARD.md",
    "competition/BUSINESS_VALUE.md",
    "competition/daily-ai",
    "src/main/java",
    "src/main/resources",
    "ui/src",
    "ai-service",
    "android/src",
    "android/assets",
    "android/res",
    "android/tools",
    "android/build.py",
    "android/README.md",
    "local-llm/server.mjs",
    "campus-inference/server.mjs",
    "campus-inference/download.py",
    "campus-inference/health.py",
    "ops",
]


def scan_repo_tree() -> tuple[list[str], int]:
    """Scan ALL Git-tracked filenames, text files, and glTF JSON chunks across the entire repository."""
    import struct
    import subprocess
    findings: list[str] = []
    scanned = 0
    skip_dirs = {".git", "__pycache__", "node_modules", "target", "dist190", "acceptance198", ".runtime", "local-data", "outputs"}
    try:
        tracked = subprocess.check_output(["git", "ls-files"], text=True, encoding="utf-8").splitlines()
        candidates = [pathlib.Path(raw) for raw in tracked if pathlib.Path(raw).is_file()]
    except Exception:
        candidates = [
            f for f in pathlib.Path(".").rglob("*")
            if f.is_file() and not any(part in skip_dirs for part in f.parts)
        ]
    findings.extend(check_frame_set({f.as_posix() for f in candidates}))
    for f in sorted(candidates):
        rel = f.as_posix()
        if any(part in skip_dirs for part in f.parts):
            continue
        if CORE_SCHOOL.search(rel):
            findings.append(f"{rel}:0: school-specific path or filename")
        if DEV_PATH.search(rel):
            findings.append(f"{rel}:0: developer-local path in filename")
        if rel in FRAME_MEMBERS:
            if linked(f.parent.lstat()) or linked(f.parent.parent.lstat()):
                findings.append(f"{rel}: linked frame directory")
            else:
                findings.extend(scan(f, rel))
            scanned += 1
            continue
        if f.suffix.lower() == ".glb":
            data = f.read_bytes()
            if len(data) > 20 and data[:4] == b"glTF":
                chunk_len = struct.unpack("<I", data[12:16])[0]
                json_text = data[20 : 20 + chunk_len].decode("utf-8", errors="replace")
                scanned += 1
                if CORE_SCHOOL.search(json_text):
                    findings.append(f"{rel}:1: school-specific term in glTF JSON chunk")
            continue
        if not is_text_name(f.name):
            continue
        if f.stat().st_size > 8_000_000:
            continue
        try:
            text = f.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            findings.append(f"{rel}: {exc}")
            continue
        scanned += 1
        for number, line in enumerate(text.splitlines(), 1):
            if CORE_SCHOOL.search(line):
                findings.append(f"{rel}:{number}: school-specific term")
            if DEV_PATH.search(line):
                findings.append(f"{rel}:{number}: developer-local disk path")
            if HIDDEN.search(line):
                findings.append(f"{rel}:{number}: hidden format or control character")
    return findings, scanned


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", action="store_true", help="scan full production repository source & docs tree")
    parser.add_argument("paths", nargs="*", default=DEFAULT_PATHS)
    args = parser.parse_args()
    findings, scanned = scan_repo_tree() if args.repo else scan_paths(args.paths)
    if findings:
        print("\n".join(findings))
        return 1
    print(f"BLIND_REVIEW_CLEAN={scanned}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
