"""Verify the post-fix same-set replay without touching the frozen V2 receipt."""
import argparse
import json
from pathlib import Path

from protocol import (REFERENCE as BASELINE, batch, canonical_bytes, corpus, old, pretty,
                      require, sha256_hex)
from receipt_pins import RECEIPT_SHA256 as BASELINE_RECEIPT_SHA256
from after_fix_protocol import PROTOCOL, REFERENCE, runtime_manifest, verify_frozen_inputs
from external_v2_protocol import paired_row, summarize
from verify_holdout import validate_java


def recount(receipt, replay_java=False):
    freeze = verify_frozen_inputs()
    baseline, raw = old.load_json_strict(BASELINE)
    require(sha256_hex(raw) == BASELINE_RECEIPT_SHA256, "baseline holdout receipt mismatch")
    cases, gold = corpus()
    require(receipt.get("protocol") == PROTOCOL and receipt.get("status") == "measured",
            "unexpected post-fix protocol")
    require(receipt.get("dataset") == "workflow_ablation_external_v2"
            and receipt.get("freezeSha256") == freeze, "post-fix dataset header mismatch")
    require(receipt.get("totalLiveCalls") == 0
            and receipt.get("sharedProposalsFrom") == "runs/holdout-v2-1/receipt.json"
            and receipt.get("sourceReceiptSha256") == BASELINE_RECEIPT_SHA256,
            "post-fix proposal provenance mismatch")
    require(receipt.get("evaluationScope") ==
            "post-fix same-set architecture replay; not a new blind set", "scope mismatch")
    require(receipt.get("runtimeFiles") == runtime_manifest(), "post-fix runtime source drift")
    rows = receipt.get("rows")
    require(isinstance(rows, list) and len(rows) == 30, "incomplete post-fix rows")
    rebuilt = []
    for case, row, base in zip(cases, rows, baseline["rows"], strict=True):
        require(row.get("id") == case["id"] and row.get("category") == case["category"],
                "post-fix row order mismatch at " + case["id"])
        require(row.get("proposal") == base["proposal"], "proposal differs from baseline at " + case["id"])
        validate_java(row["armB"]["normalized"])
        expected = paired_row(case, gold[case["id"]], base["proposal"], row["armB"]["normalized"])
        require(canonical_bytes(expected) == canonical_bytes(row), "post-fix row drift at " + case["id"])
        rebuilt.append(expected)
    metrics = summarize(rebuilt, baseline["rows"])
    require(canonical_bytes(metrics) == canonical_bytes(receipt.get("metrics")),
            "post-fix metrics drift")
    if replay_java:
        from external_java_after_fix import replay
        replayed = replay(batch(cases, [row["proposal"] for row in rebuilt]))
        for row in rebuilt:
            require(canonical_bytes(replayed[row["id"]]) ==
                    canonical_bytes(row["armB"]["normalized"]),
                    "post-fix Java replay mismatch at " + row["id"])
    return metrics


def verify(path=REFERENCE, replay_java=False):
    data, raw = old.load_json_strict(path)
    digest = sha256_hex(raw)
    require(raw == pretty(data) and not old.SECRET_LEAK_RE.search(raw.decode()),
            "unsafe or noncanonical post-fix receipt")
    try:
        from after_fix_pins import RECEIPT_SHA256
    except ImportError:
        RECEIPT_SHA256 = ""
    if path.resolve() == REFERENCE.resolve() and RECEIPT_SHA256:
        require(digest == RECEIPT_SHA256, "registered post-fix receipt mismatch")
    metrics = recount(data, replay_java)
    return {"status": "measured_post_fix_replay", "protocol": PROTOCOL,
            "freezeSha256": data["freezeSha256"], "receiptSha256": digest,
            "javaReplayed": 30 if replay_java else 0, "metrics": metrics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, default=REFERENCE)
    parser.add_argument("--replay-java", action="store_true")
    args = parser.parse_args()
    print(json.dumps(verify(args.receipt, args.replay_java), ensure_ascii=False, indent=2))
