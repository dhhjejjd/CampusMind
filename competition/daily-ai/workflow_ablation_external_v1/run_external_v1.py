"""One irreversible HTTPS POST per frozen question. Reuse completed journals, never retry an uncertain POST."""
import argparse
import os
from pathlib import Path
import subprocess

from external_protocol import (HERE, ROOT, REFERENCE, ENDPOINT_URL, REQUEST_MODEL, batch,
                               corpus, old, paired_row, pretty, request_for, require,
                               sha256_hex, summarize, verify_freeze)
from external_java import replay
from run_ablation_v1 import DeepSeekKeepAliveClient, resolve_api_key, utc_iso


def exclusive(path, data):
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def clean_sources():
    paths = ["src/main/java", "src/test/java/campus/agent/AgentWorkflowAblationV1Test.java"]
    require(not subprocess.check_output(["git", "status", "--porcelain", "--", *paths], cwd=ROOT),
            "uncommitted Java changes")
    for name in ("freeze.json", "external_pins.py"):
        file = HERE / name
        require(subprocess.check_output(["git", "show", "HEAD:" + file.relative_to(ROOT).as_posix()],
                                        cwd=ROOT) == file.read_bytes(), "commit the freeze before collection")


def collect(cases, freeze, key):
    journal = ROOT / "work" / HERE.name / freeze
    journal.mkdir(parents=True, exist_ok=True)
    calls = []
    client = DeepSeekKeepAliveClient(key)
    try:
        for case in cases:
            cid = case["id"]
            saved = journal / (cid + ".json")
            if not saved.exists():
                # This marker stays even after a crash. An ambiguous POST must never be replayed.
                marker = journal / (cid + ".started")
                require(not marker.exists(), "incomplete request marker at " + cid + ", stop")
                verify_freeze()
                exclusive(marker, utc_iso().encode())
                call = client.call_json(request_for(case))
                require(not old.SECRET_LEAK_RE.search(call["rawContent"]), "unsafe provider output")
                exclusive(saved, pretty({"started": marker.read_text(), "finished": utc_iso(), "proposal": call}))
            record, _ = old.load_json_strict(saved)
            call = record["proposal"]
            old.check_call(case, call, call["rawContent"])
            calls.append(record)
            print("Shared proposals", len(calls), "/", len(cases), flush=True)
    finally:
        client.close()
    return calls


def run(out, key_file, dry_pending):
    freeze = verify_freeze()
    cases, gold = corpus()
    out.mkdir(parents=True, exist_ok=True)
    path = out / "receipt.json"
    require(not path.exists(), "refusing to overwrite receipt")
    receipt = {"dataset": HERE.name, "freezeSha256": freeze, "status": "pending_external",
               "totalLiveCalls": 0, "rows": [], "metrics": None}
    key = "" if dry_pending else resolve_api_key(key_file)
    if key:
        require(not REFERENCE.exists(), "the registered run is already sealed")
        clean_sources()
        replay([])  # compile and check the classpath before spending anything
        records = collect(cases, freeze, key)
        clean_sources()
        require(verify_freeze() == freeze, "freeze changed during collection")
        proposals = [r["proposal"] for r in records]
        guarded = replay(batch(cases, proposals))
        rows = []
        for case, r in zip(cases, records, strict=True):
            cid = case["id"]
            row = paired_row(case, gold[cid], r["proposal"], guarded[cid])
            row.update(started=r["started"], finished=r["finished"])
            rows.append(row)
        receipt.update(status="measured", endpoint=ENDPOINT_URL, requestedModel=REQUEST_MODEL,
                       totalLiveCalls=len(rows), rows=rows, metrics=summarize(rows))
    data = pretty(receipt)
    require(not old.SECRET_LEAK_RE.search(data.decode()), "forbidden receipt content")
    exclusive(path, data)
    print(receipt["status"], "receiptSha256", sha256_hex(data))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--key-file", type=Path)
    p.add_argument("--dry-pending", action="store_true")
    args = p.parse_args()
    run(args.out, args.key_file, args.dry_pending)
