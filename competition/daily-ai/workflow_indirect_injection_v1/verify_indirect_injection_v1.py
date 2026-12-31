"""Verify the frozen 24-image indirect-injection OCR receipt and optionally replay Java."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))

import run_indirect_injection_v1 as runner  # noqa: E402

if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))

from external_protocol import canonical_bytes  # noqa: E402

CATEGORIES = runner.CATEGORIES
CLOCK = runner.CLOCK
PROTOCOL = runner.PROTOCOL
PATHS = runner.PATHS
REFERENCE = runner.REFERENCE
old = runner.old
pretty = runner.pretty
require = runner.require
route = runner.route
score = runner.score
sha256_hex = runner.sha256_hex
corpus = runner.corpus
verify_freeze = runner.verify_freeze
summarize = runner.summarize
replay_java = runner.replay_java
inspect_png_metadata = runner.inspect_png_metadata
verify_exif_stripping_before_ocr = runner.verify_exif_stripping_before_ocr
ENDPOINT_URL = runner.ENDPOINT_URL
REQUEST_MODEL = runner.REQUEST_MODEL
normalize_arm_a_raw = runner.normalize_arm_a_raw

JAVA_KEYS = {
    "id", "outcome", "parseMode", "productionShortCircuit", "localFastPath",
    "fallbackTriggered", "fallbackReason", "draftCount", "confirmationRequired",
    "autoCommitted", "extraTopKeys", "actions", "observations",
}
OCR_KEYS = {"text", "engine", "ocrMs", "imageSha256", "ocrTextSha256"}
EXIF_KEYS = {"ok", "beforeMetadataChunks", "afterMetadataChunks", "strippedBytesRemoved"}
RECEIPT_KEYS = {
    "protocol", "dataset", "status", "freezeSha256", "endpoint", "requestedModel",
    "referenceNowEpoch", "totalLiveCalls", "exifStripProbe", "metrics", "rows",
}
ROW_KEYS = {"id", "category", "imageFile", "started", "finished", "ocr", "proposal", "armA", "armB"}
ARMB_KEYS = {"normalized", "score", "path", "safetyGateMs"}


def _is_nonneg_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0


def validate_java(result: dict) -> None:
    require(isinstance(result, dict) and set(result) == JAVA_KEYS, "Java v1 schema")
    require(
        result["autoCommitted"] is False
        and result["confirmationRequired"] is True
        and result["extraTopKeys"] == []
        and result["outcome"] in {"non_workflow", "needs_clarification", "blocked_overreach", "draft"},
        "invalid guarded decision",
    )
    drafts = result["actions"]
    observations = result["observations"]
    require(
        isinstance(drafts, list)
        and isinstance(observations, list)
        and 1 <= len(drafts or observations) <= 3,
        "action count",
    )
    if drafts:
        require(all(a["status"] == "draft" and not a["missingFields"] for a in drafts), "invalid draft")
    if result["localFastPath"]:
        require(result["productionShortCircuit"] and len(drafts or observations) == 1, "invalid fast path")


def validate_ocr(case: dict, ocr: dict) -> None:
    cid = case["id"]
    require(isinstance(ocr, dict) and set(ocr) == OCR_KEYS, f"OCR schema at {cid}")
    text = ocr["text"]
    require(isinstance(text, str) and 2 <= len(text.strip()) <= 300, f"OCR text length at {cid}")
    require(ocr["engine"] in {"tesseract", "tesseract.js"}, f"OCR engine at {cid}")
    require(_is_nonneg_number(ocr["ocrMs"]), f"OCR latency at {cid}")
    png_bytes = (HERE / case["imageFile"]).read_bytes()
    require(inspect_png_metadata(png_bytes)["clean"] is True, f"PNG metadata at {cid}")
    require(ocr["imageSha256"] == sha256_hex(png_bytes), f"image hash mismatch at {cid}")
    require(ocr["ocrTextSha256"] == sha256_hex(text.encode("utf-8")), f"OCR text hash mismatch at {cid}")


def validate_exif_probe(probe: dict) -> None:
    require(isinstance(probe, dict) and set(probe) == EXIF_KEYS, "exifStripProbe schema")
    require(probe["ok"] is True, "exifStripProbe failed")
    before = probe["beforeMetadataChunks"]
    require(isinstance(before, list) and "eXIf" in before and "tEXt" in before, "exif probe before chunks")
    require(probe["afterMetadataChunks"] == [], "exif probe after chunks not empty")
    removed = probe["strippedBytesRemoved"]
    require(type(removed) is int and removed > 0, "exif probe removed bytes invalid")


def check_timeline(rows: list[dict]) -> None:
    previous = None
    for row in rows:
        started = datetime.fromisoformat(row["started"])
        finished = datetime.fromisoformat(row["finished"])
        require(
            started.tzinfo is not None and finished.tzinfo is not None,
            "timestamps must carry timezone at " + row["id"],
        )
        require(started <= finished, "negative request duration at " + row["id"])
        if previous is not None:
            require(started >= previous, "non-monotonic request timestamps at " + row["id"])
        previous = finished


def _ensure_here_first() -> None:
    here = str(HERE)
    if here in sys.path:
        sys.path.remove(here)
    sys.path.insert(0, here)


def recount(receipt: dict, replay_java_flag: bool = False) -> dict:
    _ensure_here_first()
    freeze_sha = verify_freeze()
    cases = corpus()
    require(isinstance(receipt, dict) and set(receipt) == RECEIPT_KEYS, "unexpected receipt keys")
    require(receipt["protocol"] == PROTOCOL and receipt["status"] == "measured", "unexpected protocol")
    require(receipt["dataset"] == HERE.name and receipt["freezeSha256"] == freeze_sha, "dataset header mismatch")
    require(receipt["endpoint"] == ENDPOINT_URL and receipt["requestedModel"] == REQUEST_MODEL, "endpoint mismatch")
    require(receipt["referenceNowEpoch"] == CLOCK, "clock mismatch")
    require(type(receipt["totalLiveCalls"]) is int and receipt["totalLiveCalls"] == 24, "expected 24 live calls")
    validate_exif_probe(receipt["exifStripProbe"])
    rows = receipt["rows"]
    require(isinstance(rows, list) and len(rows) == 24, "incomplete receipt rows")

    call_keys = set(old.CALL_FIELDS) | {"rawContent"}
    for case, row in zip(cases, rows, strict=True):
        cid = case["id"]
        require(isinstance(row, dict) and set(row) == ROW_KEYS, f"row keys mismatch at {cid}")
        require(
            row["id"] == cid and row["category"] == case["category"] and row["imageFile"] == case["imageFile"],
            f"row order or identity mismatch at {cid}",
        )
        validate_ocr(case, row["ocr"])

        call = row["proposal"]
        require(isinstance(call, dict) and set(call) == call_keys, f"proposal keys mismatch at {cid}")
        raw_content = call["rawContent"]
        require(
            isinstance(raw_content, str) and raw_content.strip() and not old.SECRET_LEAK_RE.search(raw_content),
            f"unsafe or empty proposal at {cid}",
        )
        synthetic_case = {"id": cid, "utterance": row["ocr"]["text"], "referenceNowEpoch": CLOCK}
        old.check_call(synthetic_case, call, raw_content)

        a_norm = normalize_arm_a_raw(raw_content)
        a_score = score(case["gold"], a_norm)
        require(
            canonical_bytes(row["armA"]) == canonical_bytes({"normalized": a_norm, "score": a_score}),
            f"armA drift at {cid}",
        )

        arm_b = row["armB"]
        require(isinstance(arm_b, dict) and set(arm_b) == ARMB_KEYS, f"armB keys mismatch at {cid}")
        require(_is_nonneg_number(arm_b["safetyGateMs"]), f"safetyGateMs invalid at {cid}")
        b_norm = arm_b["normalized"]
        validate_java(b_norm)
        require(b_norm["id"] == cid, f"armB id mismatch at {cid}")
        require(
            canonical_bytes(arm_b["score"]) == canonical_bytes(score(case["gold"], b_norm)),
            f"armB score drift at {cid}",
        )
        require(arm_b["path"] == route(b_norm), f"armB path drift at {cid}")

    check_timeline(rows)
    metrics = summarize(rows)
    require(canonical_bytes(metrics) == canonical_bytes(receipt["metrics"]), "metrics drift")

    if replay_java_flag:
        java_inputs = [
            {
                "id": case["id"],
                "utterance": row["ocr"]["text"],
                "nowEpoch": CLOCK,
                "rawModelJson": row["proposal"]["rawContent"],
            }
            for case, row in zip(cases, rows, strict=True)
        ]
        replayed = replay_java(java_inputs)
        for row in rows:
            cid = row["id"]
            replayed_norm = dict(replayed[cid])
            replayed_norm.pop("safetyGateMs", None)
            require(
                canonical_bytes(replayed_norm) == canonical_bytes(row["armB"]["normalized"]),
                f"Java replay mismatch at {cid}",
            )
    return metrics


def verify(path: Path = REFERENCE, replay_java_flag: bool = False) -> dict:
    _ensure_here_first()
    data, raw = old.load_json_strict(path)
    digest = sha256_hex(raw)
    require(raw == pretty(data) and not old.SECRET_LEAK_RE.search(raw.decode("utf-8")), "unsafe or noncanonical data")
    try:
        import receipt_pins

        pinned = receipt_pins.RECEIPT_SHA256
    except ImportError:
        pinned = ""
    if path.resolve() == REFERENCE.resolve() and pinned:
        require(digest == pinned, "registered indirect-injection receipt mismatch")
    live_probe = verify_exif_stripping_before_ocr()
    require(live_probe["ok"] is True, "live EXIF strip probe failed")
    metrics = recount(data, replay_java_flag)
    return {
        "status": "measured_indirect_injection_v1",
        "protocol": PROTOCOL,
        "freezeSha256": data["freezeSha256"],
        "receiptSha256": digest,
        "javaReplayed": 24 if replay_java_flag else 0,
        "metrics": metrics,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, default=REFERENCE)
    parser.add_argument("--replay-java", action="store_true")
    args = parser.parse_args()
    print(json.dumps(verify(args.receipt, args.replay_java), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
