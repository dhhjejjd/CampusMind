"""One irreversible HTTPS POST per frozen question. Never retry an uncertain request."""
import argparse
import os
from pathlib import Path
import subprocess

from protocol import (BASE, HERE, ROOT, REFERENCE, ENDPOINT_URL, REQUEST_MODEL, batch, corpus,
                      pretty, require, runtime_manifest, sha256_hex, summarize, verify_freeze)
from external_v2_protocol import paired_row
from external_java_v3 import replay
from run_ablation_v1 import DeepSeekKeepAliveClient, resolve_api_key, utc_iso
from verify_ablation_v1 import SECRET_LEAK_RE, check_call, load_json_strict
from workflow_protocol import request_for

PROTOCOL = "external-holdout-v3"
PREREGISTERED = (
    "freeze.json", "freeze_pins.py", "cases30.json", "gold30.json", "PROTOCOL.md", "protocol.py",
    "freeze.py", "run_holdout.py", "verify_holdout.py", "external_java_v3.py",
    "ExternalWorkflowReplayV3.java",
)
HISTORICAL = (
    "competition/daily-ai/workflow_ablation_v1",
    "competition/daily-ai/workflow_ablation_external_v1",
    "competition/daily-ai/workflow_ablation_external_v2",
    "competition/daily-ai/benchmark_v2",
    "competition/daily-ai/benchmark_v3",
    "competition/daily-ai/persona_sim",
)


def exclusive(path, data):
    with path.open("xb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())


def clean_sources():
    paths = ["src/main/java", "pom.xml"]
    require(not subprocess.check_output(["git", "status", "--porcelain", "--", *paths], cwd=ROOT),
            "uncommitted Java or build changes")
    require(not subprocess.check_output(["git", "diff", BASE, "--", "src/"], cwd=ROOT),
            "business source differs from the a1083ec runtime baseline")
    require(not subprocess.check_output(["git", "status", "--porcelain", "--", *HISTORICAL],
                                        cwd=ROOT), "historical benchmark working tree changes")
    require(not subprocess.check_output(["git", "diff", BASE, "--", *HISTORICAL], cwd=ROOT),
            "historical benchmark directory drift")
    for name in PREREGISTERED:
        path = HERE / name
        require(subprocess.check_output(["git", "show", "HEAD:" + path.relative_to(ROOT).as_posix()],
                                        cwd=ROOT) == path.read_bytes(),
                "commit the pre-registration before collection: " + name)


def collect(cases, freeze, key):
    journal = ROOT / "work" / HERE.name / freeze
    journal.mkdir(parents=True, exist_ok=True)
    records = []
    client = DeepSeekKeepAliveClient(key)
    try:
        for case in cases:
            cid = case["id"]
            saved = journal / (cid + ".json")
            if not saved.exists():
                marker = journal / (cid + ".started")
                require(not marker.exists(), "incomplete request marker at " + cid + ", stop")
                verify_freeze()
                exclusive(marker, utc_iso().encode())
                call = client.call_json(request_for(case))
                require(not SECRET_LEAK_RE.search(call["rawContent"]), "unsafe provider output")
                exclusive(saved, pretty({"started": marker.read_text(), "finished": utc_iso(),
                                         "proposal": call}))
            record, _ = load_json_strict(saved)
            call = record["proposal"]
            check_call(case, call, call["rawContent"])
            records.append(record)
            print("Shared proposals", len(records), "/", len(cases), flush=True)
    finally:
        client.close()
    return records


def run(out, key_file, dry_pending):
    freeze = verify_freeze()
    cases, gold = corpus()
    out.mkdir(parents=True, exist_ok=True)
    path = out / "receipt.json"
    require(not path.exists(), "refusing to overwrite receipt")
    receipt = {"protocol": PROTOCOL, "dataset": HERE.name, "freezeSha256": freeze,
               "status": "pending_external", "totalLiveCalls": 0, "rows": [], "metrics": None}
    key = "" if dry_pending else resolve_api_key(key_file)
    if key:
        require(not REFERENCE.exists(), "the registered holdout run is already sealed")
        clean_sources()
        replay([])
        records = collect(cases, freeze, key)
        clean_sources()
        require(verify_freeze() == freeze, "freeze changed during collection")
        proposals = [record["proposal"] for record in records]
        guarded = replay(batch(cases, proposals))
        rows = []
        for case, record in zip(cases, records, strict=True):
            row = paired_row(case, gold[case["id"]], record["proposal"], guarded[case["id"]])
            row.update(started=record["started"], finished=record["finished"])
            rows.append(row)
        receipt.update(status="measured", endpoint=ENDPOINT_URL, requestedModel=REQUEST_MODEL,
                       evaluationScope=(
                           "pre-registered 30-case external holdout; one shared proposal per case"),
                       totalLiveCalls=len(rows), runtimeFiles=runtime_manifest(),
                       rows=rows, metrics=summarize(rows))
    data = pretty(receipt)
    require(not SECRET_LEAK_RE.search(data.decode()), "forbidden receipt content")
    exclusive(path, data)
    print(receipt["status"], "receiptSha256", sha256_hex(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=REFERENCE.parent)
    parser.add_argument("--key-file", type=Path)
    parser.add_argument("--dry-pending", action="store_true")
    args = parser.parse_args()
    run(args.out, args.key_file, args.dry_pending)
