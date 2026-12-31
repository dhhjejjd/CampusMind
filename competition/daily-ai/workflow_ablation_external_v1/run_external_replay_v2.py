"""Replay the preserved replay-1 proposals through the new architecture. No provider calls."""
import argparse
from pathlib import Path

from external_protocol import HERE, batch, corpus, old, pretty, require, sha256_hex
from external_java_v2 import replay
from external_v2_protocol import paired_row, summarize
from verify_external_v1 import RECEIPT_SHA256
from verify_external_v2 import PROTOCOL, REFERENCE, runtime_manifest, verify_historical_inputs


def build():
    freeze = verify_historical_inputs()
    baseline, raw = old.load_json_strict(HERE / "runs/external-replay-1/receipt.json")
    require(sha256_hex(raw) == RECEIPT_SHA256, "replay-1 receipt mismatch")
    cases, gold = corpus()
    proposals = [row["proposal"] for row in baseline["rows"]]
    guarded = replay(batch(cases, proposals))
    rows = [paired_row(case, gold[case["id"]], proposal, guarded[case["id"]])
            for case, proposal in zip(cases, proposals, strict=True)]
    receipt = {
        "protocol": PROTOCOL,
        "dataset": HERE.name,
        "freezeSha256": freeze,
        "status": "measured",
        "evaluationScope": "post-hoc same-set architecture replay; not a new blind set",
        "totalLiveCalls": 0,
        "sharedProposalsFrom": "runs/external-replay-1/receipt.json",
        "sourceReceiptSha256": RECEIPT_SHA256,
        "runtimeFiles": runtime_manifest(),
        "rows": rows,
        "metrics": summarize(rows, baseline["rows"]),
    }
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=REFERENCE)
    args = parser.parse_args()
    require(not args.out.exists(), "refusing to overwrite an existing replay receipt")
    data = pretty(build())
    require(not old.SECRET_LEAK_RE.search(data.decode()), "forbidden receipt content")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(data)
    print("replay-2 receiptSha256", sha256_hex(data))


if __name__ == "__main__":
    main()
