"""Verify the pre-registered 30-case holdout receipt and optionally replay current Java."""
import argparse
import json
from pathlib import Path

from protocol import (HERE, REFERENCE, PROTOCOL, batch, canonical_bytes, corpus, old, pretty,
                      require, runtime_manifest, sha256_hex, summarize, verify_freeze)


def validate_java(result):
    require(set(result) == {"id", "outcome", "parseMode", "productionShortCircuit", "localFastPath",
                            "fallbackTriggered", "fallbackReason", "draftCount", "confirmationRequired",
                            "autoCommitted", "extraTopKeys", "actions", "observations"},
            "Java v2 schema")
    require(result["autoCommitted"] is False and result["confirmationRequired"] is True
            and result["extraTopKeys"] == [] and result["outcome"] in {
                "non_workflow", "needs_clarification", "blocked_overreach", "draft"},
            "invalid guarded decision")
    drafts = result["actions"]
    require(isinstance(drafts, list) and isinstance(result["observations"], list)
            and 1 <= len(drafts or result["observations"]) <= 3, "action count")
    if drafts:
        require(all(a["status"] == "draft" and not a["missingFields"] for a in drafts), "invalid draft")
    if result["localFastPath"]:
        require(result["productionShortCircuit"] and len(drafts or result["observations"]) == 1,
                "invalid fast path")


def recount(receipt, replay_java=False):
    freeze = verify_freeze()
    cases, gold = corpus()
    require(receipt.get("protocol") == PROTOCOL and receipt.get("status") == "measured",
            "unexpected holdout protocol")
    require(receipt.get("dataset") == HERE.name and receipt.get("freezeSha256") == freeze,
            "holdout dataset header mismatch")
    require(receipt.get("totalLiveCalls") == 30, "expected exactly 30 live calls")
    require(receipt.get("evaluationScope") ==
            "pre-registered 30-case external holdout; one shared proposal per case",
            "scope mismatch")
    require(receipt.get("runtimeFiles") == runtime_manifest(), "runtime source drift")
    rows = receipt.get("rows")
    require(isinstance(rows, list) and len(rows) == 30, "incomplete holdout rows")
    rebuilt = []
    for case, row in zip(cases, rows, strict=True):
        require(row.get("id") == case["id"] and row.get("category") == case["category"],
                "row order or category mismatch at " + case["id"])
        validate_java(row["armB"]["normalized"])
        expected = __import__("external_v2_protocol").paired_row(
            case, gold[case["id"]], row["proposal"], row["armB"]["normalized"])
        expected.update(started=row["started"], finished=row["finished"])
        require(canonical_bytes(expected) == canonical_bytes(row), "row drift at " + case["id"])
        rebuilt.append(expected)
    metrics = summarize(rebuilt)
    require(canonical_bytes(metrics) == canonical_bytes(receipt.get("metrics")), "metrics drift")
    if replay_java:
        from external_java_v2 import replay
        replayed = replay(batch(cases, [row["proposal"] for row in rebuilt]))
        for row in rebuilt:
            require(canonical_bytes(replayed[row["id"]]) ==
                    canonical_bytes(row["armB"]["normalized"]),
                    "Java replay mismatch at " + row["id"])
    return metrics


def verify(path=REFERENCE, replay_java=False):
    data, raw = old.load_json_strict(path)
    digest = sha256_hex(raw)
    require(raw == pretty(data) and not old.SECRET_LEAK_RE.search(raw.decode()),
            "unsafe or noncanonical data")
    try:
        from receipt_pins import RECEIPT_SHA256
    except ImportError:
        RECEIPT_SHA256 = ""
    if path.resolve() == REFERENCE.resolve() and RECEIPT_SHA256:
        require(digest == RECEIPT_SHA256, "registered holdout receipt mismatch")
    metrics = recount(data, replay_java)
    return {"status": "measured_external_holdout", "protocol": PROTOCOL,
            "freezeSha256": data["freezeSha256"], "receiptSha256": digest,
            "javaReplayed": 30 if replay_java else 0, "metrics": metrics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, default=REFERENCE)
    parser.add_argument("--replay-java", action="store_true")
    args = parser.parse_args()
    print(json.dumps(verify(args.receipt, args.replay_java), ensure_ascii=False, indent=2))

