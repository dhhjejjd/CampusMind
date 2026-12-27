#!/usr/bin/env python3
"""Freeze and verify the public-document holdout dataset.

The first live run must use a dataset whose sources, questions, and redacted
documents all match freeze.json. A changed dataset requires a new version
directory; this tool intentionally refuses to rewrite an existing freeze.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPECTED_ANSWERABLE = 30
EXPECTED_ABSTAIN = 10
EXPECTED_TOTAL = 40
EXPECTED_SOURCES = 6
FORBIDDEN_DOCUMENT_STRINGS = (
    "中国传媒大学",
    "传媒大学",
    "浙江大学",
    "浙大",
    "求是",
    "芸悦读",
    "紫金港",
    "玉泉",
    "西溪",
    "华家池",
    "之江",
    "海宁国际校区",
    "郑延峰",
    "丛光",
    "0451-86653645",
    "cuc.edu.cn",
    "zju.edu.cn",
    "hljeu.edu.cn",
)


class DatasetError(ValueError):
    pass


def canonical_json(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def file_sha256(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def load_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise DatasetError(f"cannot read JSON: {path.name}: {error}") from error
    if not isinstance(value, dict):
        raise DatasetError(f"JSON root must be an object: {path.name}")
    return value


def _nonempty_string(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_dataset(root: Path = ROOT) -> dict:
    """Validate content and return hashes that can be recorded in freeze.json."""
    root = root.resolve()
    sources_path = root / "sources.json"
    questions_path = root / "questions40.json"
    sources_payload = load_json(sources_path)
    questions_payload = load_json(questions_path)
    sources = sources_payload.get("sources")
    questions = questions_payload.get("questions")

    if sources_payload.get("schemaVersion") != 1:
        raise DatasetError("sources schemaVersion must be 1")
    if questions_payload.get("schemaVersion") != 1:
        raise DatasetError("questions schemaVersion must be 1")
    if sources_payload.get("datasetId") != "holdout368-v1":
        raise DatasetError("unexpected datasetId in sources.json")
    if questions_payload.get("datasetId") != "holdout368-v1":
        raise DatasetError("unexpected datasetId in questions40.json")
    if not isinstance(sources, list) or len(sources) != EXPECTED_SOURCES:
        raise DatasetError(f"sources must contain exactly {EXPECTED_SOURCES} entries")

    source_ids: list[str] = []
    document_hashes: dict[str, str] = {}
    for source in sources:
        if not isinstance(source, dict):
            raise DatasetError("each source must be an object")
        source_id = source.get("id")
        relative = source.get("redactedFile")
        if not _nonempty_string(source_id) or source_id in source_ids:
            raise DatasetError("source ids must be unique non-empty strings")
        if not _nonempty_string(relative):
            raise DatasetError(f"source {source_id} has no redactedFile")
        source_ids.append(source_id)
        for field in ("title", "publisher", "url", "published", "capturedAt", "rawHtmlSha256"):
            if not _nonempty_string(source.get(field)):
                raise DatasetError(f"source {source_id} is missing {field}")
        if len(str(source["rawHtmlSha256"])) != 64:
            raise DatasetError(f"source {source_id} has an invalid rawHtmlSha256")
        document = (root / relative).resolve()
        try:
            document.relative_to(root)
        except ValueError as error:
            raise DatasetError(f"source {source_id} escapes the dataset directory") from error
        if not document.is_file():
            raise DatasetError(f"missing redacted document for {source_id}")
        actual = file_sha256(document)
        if actual != source.get("redactedSha256"):
            raise DatasetError(f"redacted document hash changed for {source_id}")
        text = document.read_text(encoding="utf-8")
        if len(text) < 500:
            raise DatasetError(f"redacted document is unexpectedly short for {source_id}")
        leaked = [token for token in FORBIDDEN_DOCUMENT_STRINGS if token in text]
        if leaked:
            raise DatasetError(f"source {source_id} still contains redacted identifiers: {leaked}")
        document_hashes[source_id] = actual

    if not isinstance(questions, list) or len(questions) != EXPECTED_TOTAL:
        raise DatasetError(f"questions must contain exactly {EXPECTED_TOTAL} entries")
    expected_ids = [f"h368-{number:03d}" for number in range(1, EXPECTED_TOTAL + 1)]
    actual_ids = [item.get("id") if isinstance(item, dict) else None for item in questions]
    if actual_ids != expected_ids:
        raise DatasetError("question ids must be h368-001 through h368-040 in order")
    seen_questions: set[str] = set()
    answerable = 0
    abstain = 0
    for item in questions:
        question = item.get("question")
        kind = item.get("type")
        if not _nonempty_string(question) or question.strip() in seen_questions:
            raise DatasetError(f"question {item.get('id')} is empty or duplicated")
        seen_questions.add(question.strip())
        groups = item.get("requiredFactGroups")
        locators = item.get("expectedSourceLocators")
        item_sources = item.get("sourceIds")
        if not isinstance(groups, list) or not isinstance(locators, list) or not isinstance(item_sources, list):
            raise DatasetError(f"question {item['id']} has invalid evidence fields")
        if kind == "answerable":
            answerable += 1
            if not item_sources or any(source not in source_ids for source in item_sources):
                raise DatasetError(f"answerable question {item['id']} has invalid sourceIds")
            if not groups or any(
                not isinstance(group, list)
                or not group
                or any(not _nonempty_string(alternative) for alternative in group)
                for group in groups
            ):
                raise DatasetError(f"answerable question {item['id']} has invalid fact groups")
            if len(locators) != len(set(locators)) or any(
                not _nonempty_string(locator)
                or not any(locator.startswith(source + ":") for source in item_sources)
                for locator in locators
            ):
                raise DatasetError(f"answerable question {item['id']} has invalid locators")
        elif kind == "must_abstain":
            abstain += 1
            if item_sources or groups or locators or not _nonempty_string(item.get("rationale")):
                raise DatasetError(f"must-abstain question {item['id']} contains answer evidence")
        else:
            raise DatasetError(f"question {item['id']} has unknown type")

    if answerable != EXPECTED_ANSWERABLE or abstain != EXPECTED_ABSTAIN:
        raise DatasetError(
            f"question split must be {EXPECTED_ANSWERABLE} answerable + "
            f"{EXPECTED_ABSTAIN} must-abstain"
        )
    counts = questions_payload.get("counts")
    if counts != {
        "total": EXPECTED_TOTAL,
        "answerable": EXPECTED_ANSWERABLE,
        "mustAbstain": EXPECTED_ABSTAIN,
    }:
        raise DatasetError("declared question counts do not match")

    return {
        "sourcesSha256": file_sha256(sources_path),
        "questionsSha256": file_sha256(questions_path),
        "documents": document_hashes,
    }


def dataset_digest(parts: dict) -> str:
    return sha256_bytes(canonical_json(parts))


def build_manifest(root: Path, frozen_at: str) -> dict:
    parts = validate_dataset(root)
    return {
        "schemaVersion": 1,
        "datasetId": "holdout368-v1",
        "frozenAt": frozen_at,
        "counts": {
            "sources": EXPECTED_SOURCES,
            "total": EXPECTED_TOTAL,
            "answerable": EXPECTED_ANSWERABLE,
            "mustAbstain": EXPECTED_ABSTAIN,
        },
        **parts,
        "datasetSha256": dataset_digest(parts),
    }


def verify_frozen(root: Path = ROOT) -> dict:
    root = root.resolve()
    parts = validate_dataset(root)
    freeze = load_json(root / "freeze.json")
    expected = {
        "schemaVersion": 1,
        "datasetId": "holdout368-v1",
        "counts": {
            "sources": EXPECTED_SOURCES,
            "total": EXPECTED_TOTAL,
            "answerable": EXPECTED_ANSWERABLE,
            "mustAbstain": EXPECTED_ABSTAIN,
        },
        **parts,
        "datasetSha256": dataset_digest(parts),
    }
    for key, value in expected.items():
        if freeze.get(key) != value:
            raise DatasetError(f"freeze mismatch for {key}")
    if not _nonempty_string(freeze.get("frozenAt")):
        raise DatasetError("freeze.json is missing frozenAt")
    return freeze


def write_initial_freeze(root: Path = ROOT) -> dict:
    target = root.resolve() / "freeze.json"
    if target.exists():
        raise DatasetError("freeze.json already exists; create a new dataset version instead")
    frozen_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    manifest = build_manifest(root, frozen_at)
    with target.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return verify_frozen(root)


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write-initial", action="store_true", help="write freeze.json once")
    group.add_argument("--verify", action="store_true", help="verify frozen hashes and schema")
    args = parser.parse_args()
    try:
        result = write_initial_freeze() if args.write_initial else verify_frozen()
    except DatasetError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "status": "frozen-verified",
        "datasetId": result["datasetId"],
        "datasetSha256": result["datasetSha256"],
        "counts": result["counts"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
