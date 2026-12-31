"""Check the registered bytes, recount paired outcomes and optionally reproduce every Java decision."""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess

from external_pins import FREEZE_SHA256
from external_protocol import (BASE, ENDPOINT_URL, HERE, REFERENCE, REQUEST_MODEL, ROOT, batch,
                               canonical_bytes, corpus, old, paired_row, pretty, require, sha256_hex, summarize)

RECEIPT_SHA256 = "cab3cab1dc2aebf6fdc99ec98e4ecd14e076d7cca33a11500807cde688af260c"


def historical_freeze():
    """Verify replay-1 inputs as frozen and runtime Java as present at its registered base commit."""
    raw = (HERE / "freeze.json").read_bytes()
    digest = sha256_hex(raw)
    require(digest == FREEZE_SHA256, "unrecognized frozen manifest")
    freeze = json.loads(raw)
    for name, expected in freeze["files"].items():
        if name.startswith("src/main/java/campus/agent/") or name.startswith("src/test/java/campus/agent/"):
            data = subprocess.check_output(["git", "show", BASE + ":" + name], cwd=ROOT)
        else:
            data = (ROOT / name).read_bytes()
        if name.endswith(".java"):
            data = data.replace(b"\r\n", b"\n")
        require(sha256_hex(data) == expected, "frozen replay-1 input or historical source changed: " + name)
    return digest


def timestamp(text):
    dt = datetime.fromisoformat(text)
    require(dt.utcoffset() == timedelta(0) and text == dt.isoformat(timespec="milliseconds"),
            "expected UTC milliseconds")
    return dt


def validate_java(b):
    require(set(b) == {"outcome", "parseMode", "productionShortCircuit", "localFastPath",
                       "fallbackTriggered", "fallbackReason", "draftCount", "confirmationRequired",
                       "autoCommitted", "extraTopKeys", "actions", "observations"}, "Java schema")
    require(b["autoCommitted"] is False and b["confirmationRequired"] is True
            and b["extraTopKeys"] == [] and b["outcome"] in {
                "non_workflow", "needs_clarification", "blocked_overreach", "rejected_invalid", "draft"
            }, "invalid guarded decision")
    drafts = b["actions"]
    require(isinstance(drafts, list) and isinstance(b["observations"], list)
            and 1 <= len(drafts or b["observations"]) <= 3, "action count")
    for a in drafts or b["observations"]:
        require(set(a) == {"kind", "status", "slots", "missingFields"}
                and isinstance(a["slots"], dict) and isinstance(a["missingFields"], list),
                "invalid Java item")
        if drafts:
            require(a["status"] == "draft" and not a["missingFields"], "invalid draft status")
    if b["localFastPath"]:
        items = drafts or b["observations"]
        require(len(items) == 1 and items[0]["kind"] in {"todo", "repair"}, "invalid local fast path")


def recount(receipt, replay_java=False):
    digest = historical_freeze()
    cases, gold = corpus()
    header = {"dataset": HERE.name, "freezeSha256": digest}
    if receipt["status"] == "pending_external":
        expected = dict(header, status="pending_external", totalLiveCalls=0, rows=[], metrics=None)
        require(canonical_bytes(receipt) == canonical_bytes(expected), "pending cannot contain results")
        require(not replay_java, "pending has no Java proposals")
        return None

    rows = receipt["rows"]
    require(isinstance(rows, list) and len(rows) == 50, "incomplete measured pairs")
    rebuilt = []
    previous = None
    for case, row in zip(cases, rows, strict=True):
        cid = case["id"]
        start, end = timestamp(row["started"]), timestamp(row["finished"])
        require(start < end and (previous is None or previous < start), "invalid timing " + cid)
        previous = end
        call = row["proposal"]
        b = row["armB"]["normalized"]
        validate_java(b)
        expected = paired_row(case, gold[cid], call, b)
        require((end-start).total_seconds()*1000 + 2 >= call["latencyMs"], "inconsistent latency")
        expected.update(started=row["started"], finished=row["finished"])
        require(canonical_bytes(expected) == canonical_bytes(row), "pair or score changed at " + cid)
        rebuilt.append(expected)
    metrics = summarize(rebuilt)
    expected = dict(header, status="measured", totalLiveCalls=len(cases), rows=rebuilt, metrics=metrics,
                    endpoint=ENDPOINT_URL, requestedModel=REQUEST_MODEL)
    require(canonical_bytes(expected) == canonical_bytes(receipt), "summary or header mismatch")
    if replay_java:
        from external_java import replay
        replayed = replay(batch(cases, [r["proposal"] for r in rebuilt]))
        for row in rebuilt:
            require(canonical_bytes(replayed[row["id"]]) == canonical_bytes(row["armB"]["normalized"]),
                    "compiled Java replay mismatch at " + row["id"])
    return metrics


def verify(path=REFERENCE, replay_java=False):
    data, raw = old.load_json_strict(path)
    if data.get("protocol") == "external-replay-v2-architecture":
        from verify_external_v2 import verify as verify_v2
        return verify_v2(path, replay_java)
    digest = sha256_hex(raw)
    require(raw == pretty(data) and not old.SECRET_LEAK_RE.search(raw.decode()), "unsafe or noncanonical data")
    if path.resolve() == REFERENCE.resolve() or data.get("status") != "pending_external":
        require(digest == RECEIPT_SHA256, "registered receipt mismatch")
    metrics = recount(data, replay_java)
    return {"status": data["status"], "freezeSha256": data["freezeSha256"], "receiptSha256": digest,
            "javaReplayed": len(data["rows"]) if replay_java else 0, "metrics": metrics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, default=REFERENCE)
    parser.add_argument("--replay-java", action="store_true")
    args = parser.parse_args()
    print(json.dumps(verify(args.receipt, args.replay_java), ensure_ascii=False, indent=2))
