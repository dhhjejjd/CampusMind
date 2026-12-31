"""Replay frozen V2 proposals through the post-fix online Java path; no provider calls."""
import argparse
from pathlib import Path

from protocol import REFERENCE as BASELINE, batch, corpus, old, pretty, require, sha256_hex
from receipt_pins import RECEIPT_SHA256 as BASELINE_RECEIPT_SHA256
from after_fix_protocol import PROTOCOL, REFERENCE, runtime_manifest, verify_frozen_inputs
from external_java_after_fix import replay
from external_v2_protocol import paired_row, summarize


def build():
    freeze = verify_frozen_inputs()
    baseline, raw = old.load_json_strict(BASELINE)
    require(sha256_hex(raw) == BASELINE_RECEIPT_SHA256, "baseline holdout receipt mismatch")
    cases, gold = corpus()
    proposals = [row["proposal"] for row in baseline["rows"]]
    guarded = replay(batch(cases, proposals))
    rows = [paired_row(case, gold[case["id"]], proposal, guarded[case["id"]])
            for case, proposal in zip(cases, proposals, strict=True)]
    receipt = {
        "protocol": PROTOCOL,
        "dataset": "workflow_ablation_external_v2",
        "freezeSha256": freeze,
        "status": "measured",
        "evaluationScope": "post-fix same-set architecture replay; not a new blind set",
        "totalLiveCalls": 0,
        "sharedProposalsFrom": "runs/holdout-v2-1/receipt.json",
        "sourceReceiptSha256": BASELINE_RECEIPT_SHA256,
        "runtimeFiles": runtime_manifest(),
        "rows": rows,
        "metrics": summarize(rows, baseline["rows"]),
    }
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=REFERENCE)
    args = parser.parse_args()
    require(not args.out.exists(), "refusing to overwrite a post-fix replay receipt")
    data = pretty(build())
    require(not old.SECRET_LEAK_RE.search(data.decode()), "forbidden receipt content")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("xb") as file:
        file.write(data)
    print("post-fix replay receiptSha256", sha256_hex(data))


if __name__ == "__main__":
    main()
