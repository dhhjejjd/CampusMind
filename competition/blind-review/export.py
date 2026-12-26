#!/usr/bin/env python3
"""Export and verify a fail-closed, neutral blind-review display asset bundle."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import pathlib
import stat
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from check import scan_text

ROOT = HERE.parents[1]
OUT = "outputs/blind-review"
ARCHIVE = "CampusMind-blind-review-assets.zip"
RECEIPT = "blind-review-assets.json"
STAMP = (2000, 1, 1, 0, 0, 0)
MAX_FILE = 2_000_000
ALLOWED_PARTS = {
    "README.txt",
    "android/campus-profile.json",
    "manifest.json",
    "web/campus-config.json",
    "web/campus-profile.json",
}
MANUAL_GATES = [
    "identity_and_public_code_linkage",
    "third_party_assets_and_licenses",
    "team_consent_and_competition_clearance",
    "human_visual_and_metadata_review",
]
EXPECTED_PROFILE = {
    "label": "匿名评审",
    "brand": "CampusMind",
    "campus": "示范校园",
    "documentTitle": "CampusMind · 匿名评审演示",
    "venueAliases": {
        "体育馆": "示范体育馆",
        "田径场": "示范运动场",
        "图书馆总馆": "示范学习中心",
        "图书馆东馆": "示范学习分馆",
        "讲堂群": "示范讲堂",
        "南教楼": "示范教学楼",
    },
    "showSchoolName": False,
    "showSourceLinks": False,
}
SYNTHETIC_CONFIG = {
    "schemaVersion": 1,
    "featuredEventIds": [],
    "media": {},
    "eventMedia": {},
    "venues": [
        {"id": "sample-gym", "name": "体育馆", "x": 20, "y": 20},
        {"id": "sample-field", "name": "田径场", "x": 30, "y": 25},
        {"id": "sample-library", "name": "图书馆总馆", "x": 40, "y": 30},
        {"id": "sample-east", "name": "图书馆东馆", "x": 50, "y": 35},
        {"id": "sample-halls", "name": "讲堂群", "x": 60, "y": 40},
        {"id": "sample-south", "name": "南教楼", "x": 70, "y": 45},
    ],
    "schedule": {"warnOnOverlap": True, "includeOffered": True},
}
GUIDE = """中性盲审展示资产包

本包只包含展示 profile 和合成的场馆目录，不包含应用代码、数据库、账号、
真实场馆坐标、摄影素材、地图、模型或真实用户记录。它不是完整参赛包，
也不能作为匿名、许可或原创资格的放行结论。

Web：将 web/campus-profile.json 与 web/campus-config.json 放入展示资源的 assets 目录。
Android：将 android/campus-profile.json 作为应用展示配置。

manifest.json 记录每个内容的 SHA-256、扫描范围和仍需人工完成的门禁。
代码扫描不能发现图片、录音、元数据、公开代码关联或所有人为改写。
"""


def require(ok: bool) -> None:
    if not ok:
        raise ValueError("blind-review export check failed")


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def read_json(path: pathlib.Path) -> object:
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= MAX_FILE)
    require(not path.is_symlink())
    return json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique_object)


def canonical(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def validate_profile(profile: object) -> dict[str, object]:
    require(isinstance(profile, dict))
    require(profile == EXPECTED_PROFILE)
    return dict(profile)


def collect_from(web_config: object, android_profile: object) -> dict[str, bytes]:
    require(isinstance(web_config, dict) and web_config.get("schemaVersion") == 1)
    profiles = web_config.get("profiles")
    require(isinstance(profiles, dict) and "blind-review" in profiles)
    profile = validate_profile(profiles["blind-review"])
    validate_profile(android_profile)
    web_profile = {
        "schemaVersion": 1,
        "default": "blind-review",
        "profiles": {"blind-review": profile},
    }
    parts = {
        "README.txt": GUIDE.encode("utf-8"),
        "android/campus-profile.json": canonical(android_profile),
        "web/campus-config.json": canonical(SYNTHETIC_CONFIG),
        "web/campus-profile.json": canonical(web_profile),
    }
    findings = [item for name, data in parts.items() for item in scan_text(data.decode("utf-8"), name)]
    require(not findings)
    manifest = {
        "schemaVersion": 1,
        "scope": "neutral display assets only",
        "submissionReady": False,
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in sorted(parts.items())},
        "scan": {
            "result": "clean",
            "scope": "allowlisted UTF-8 text, school terms, credentials, hidden controls",
            "findings": [],
        },
        "manualGates": MANUAL_GATES,
    }
    parts["manifest.json"] = canonical(manifest)
    return inspect_parts(parts)


def collect(root: pathlib.Path) -> dict[str, bytes]:
    web = read_json(root / "src/main/webapp/assets/campus-profile.json")
    android = read_json(root / "android/assets/profiles/blind-review.json")
    return collect_from(web, android)


def member(name: str) -> None:
    path = pathlib.PurePosixPath(name)
    require(
        bool(path.parts)
        and not path.is_absolute()
        and all(part not in {"", ".", ".."} and "\\" not in part for part in path.parts)
        and path.as_posix() == name
    )


def inspect_parts(parts: dict[str, bytes]) -> dict[str, bytes]:
    require(set(parts) == ALLOWED_PARTS)
    for name, data in parts.items():
        member(name)
        require(isinstance(data, bytes) and 0 < len(data) <= MAX_FILE)
        text = data.decode("utf-8")
        require(not scan_text(text, name))
    manifest = json.loads(parts["manifest.json"].decode("utf-8"), object_pairs_hook=unique_object)
    require(isinstance(manifest, dict) and manifest.get("submissionReady") is False)
    require(manifest.get("manualGates") == MANUAL_GATES)
    expected = {
        name: hashlib.sha256(data).hexdigest()
        for name, data in sorted(parts.items())
        if name != "manifest.json"
    }
    require(manifest.get("files") == expected)
    return dict(parts)


def pack(parts: dict[str, bytes]) -> bytes:
    inspect_parts(parts)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in sorted(parts.items()):
            member(name)
            info = zipfile.ZipInfo(name, STAMP)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, data, zipfile.ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


def verify(blob: bytes, parts: dict[str, bytes]) -> None:
    inspect_parts(parts)
    require(blob == pack(parts))
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        require(not archive.comment and archive.namelist() == sorted(parts) and archive.testzip() is None)
        for item in archive.infolist():
            require(item.date_time == STAMP and not item.extra and not item.comment)
            require(archive.read(item) == parts[item.filename])


def receipt(blob: bytes, parts: dict[str, bytes]) -> dict[str, object]:
    inspect_parts(parts)
    return {
        "schemaVersion": 1,
        "status": "AUTOMATED_CHECKS_PASSED",
        "submissionReady": False,
        "scope": "neutral display assets only",
        "bundle": {
            "name": ARCHIVE,
            "sha256": hashlib.sha256(blob).hexdigest(),
            "bytes": len(blob),
            "entries": len(parts),
        },
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in sorted(parts.items())},
        "scan": {"result": "clean", "findings": []},
        "manualGates": MANUAL_GATES,
    }


def safe_output(path: pathlib.Path) -> pathlib.Path:
    require(not path.is_symlink())
    path.mkdir(parents=True, exist_ok=True)
    require(path.is_dir() and not path.is_symlink())
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=OUT, help="output directory (default: outputs/blind-review)")
    parser.add_argument("--verify", action="store_true", help="verify existing archive against allowlisted inputs")
    args = parser.parse_args()
    parts = collect(ROOT)
    requested = pathlib.Path(args.out)
    out = safe_output(requested if requested.is_absolute() else ROOT / requested)
    target = out / ARCHIVE
    report = out / RECEIPT
    for path in (target, report):
        require(not path.is_symlink() and (not path.exists() or (
            path.is_file() and path.stat().st_nlink == 1 and path.stat().st_size < 16_000_000
        )))
    payload = target.read_bytes() if args.verify else pack(parts)
    verify(payload, parts)
    encoded = canonical(receipt(payload, parts))
    if args.verify:
        require(report.read_bytes() == encoded)
    else:
        with tempfile.TemporaryDirectory(prefix="blind-export-", dir=out) as tmp:
            archive = pathlib.Path(tmp) / ARCHIVE
            result = pathlib.Path(tmp) / RECEIPT
            archive.write_bytes(payload)
            result.write_bytes(encoded)
            os.replace(archive, target)
            os.replace(result, report)
    summary = receipt(payload, parts)
    print(json.dumps({
        "status": summary["status"],
        "submissionReady": False,
        "sha256": summary["bundle"]["sha256"],
        "entries": summary["bundle"]["entries"],
        "manualGates": MANUAL_GATES,
    }, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(
            f"BLIND_EXPORT_BLOCKED ({type(error).__name__}): bundle not verified; "
            "do not use an earlier archive unless --verify succeeds.",
            file=sys.stderr,
        )
        raise SystemExit(2)
