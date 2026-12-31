"""Verify the frozen baseline receipt without equating it to the current runtime."""
import argparse
import json
from pathlib import Path

from after_fix_protocol import verify_frozen_inputs
from external_v2_protocol import paired_row
from protocol import (HERE, REFERENCE, PROTOCOL, RUNTIME_FILES, canonical_bytes, corpus, old,
                      pretty, require, sha256_hex, summarize)
from verify_holdout import validate_java


def recount(receipt):
    freeze = verify_frozen_inputs()
    cases, gold = corpus()
    require(receipt.get("protocol") == PROTOCOL and receipt.get("status") == "measured",
            "unexpected holdout protocol")
    require(receipt.get("dataset") == HERE.name and receipt.get("freezeSha256") == freeze,
            "holdout dataset header mismatch")
    require(receipt.get("totalLiveCalls") == 30, "expected exactly 30 live calls")
    require(receipt.get("evaluationScope") ==
            "pre-registered 30-case external holdout; one shared proposal per case",
            "scope mismatch")
    frozen = json.loads((HERE / "freeze.json").read_bytes())
    require(set(receipt.get("runtimeFiles", {})) == set(RUNTIME_FILES),
            "historical runtime file set drift")
    expected_runtime = {name: frozen["files"][name] for name in RUNTIME_FILES}
    require(receipt.get("runtimeFiles") == expected_runtime,
            "historical runtime source drift")
    rows = receipt.get("rows")
    require(isinstance(rows, list) and len(rows) == 30, "incomplete holdout rows")
    rebuilt = []
    for case, row in zip(cases, rows, strict=True):
        require(row.get("id") == case["id"] and row.get("category") == case["category"],
                "row order or category mismatch at " + case["id"])
        validate_java(row["armB"]["normalized"])
        expected = paired_row(case, gold[case["id"]], row["proposal"],
                              row["armB"]["normalized"])
        expected.update(started=row["started"], finished=row["finished"])
        require(canonical_bytes(expected) == canonical_bytes(row),
                "row drift at " + case["id"])
        rebuilt.append(expected)
    metrics = summarize(rebuilt)
    require(canonical_bytes(metrics) == canonical_bytes(receipt.get("metrics")),
            "metrics drift")
    return metrics


def verify(path=REFERENCE):
    data, raw = old.load_json_strict(path)
    digest = sha256_hex(raw)
    require(raw == pretty(data) and not old.SECRET_LEAK_RE.search(raw.decode()),
            "unsafe or noncanonical data")
    if path.resolve() == REFERENCE.resolve():
        from receipt_pins import RECEIPT_SHA256
        require(digest == RECEIPT_SHA256, "registered holdout receipt mismatch")
    metrics = recount(data)
    return {"status": "measured_external_holdout", "protocol": PROTOCOL,
            "freezeSha256": data["freezeSha256"], "receiptSha256": digest,
            "javaReplayed": 0, "metrics": metrics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, default=REFERENCE)
    args = parser.parse_args()
    print(json.dumps(verify(args.receipt), ensure_ascii=False, indent=2))
