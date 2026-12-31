"""Verify the post-hoc same-set architecture replay without changing replay-1."""
import argparse
import json
from pathlib import Path
import subprocess

from external_protocol import HERE, ROOT, batch, canonical_bytes, corpus, old, pretty, require, sha256_hex
from external_pins import FREEZE_SHA256
from external_v2_protocol import paired_row, summarize

V1_SHA256 = "cab3cab1dc2aebf6fdc99ec98e4ecd14e076d7cca33a11500807cde688af260c"
PROTOCOL = "external-replay-v2-architecture"
REFERENCE = HERE / "runs/external-replay-2/receipt.json"
REPLAY2_COMMIT = "30048145049bc1f042563ffc4dab178aab58f6a1"
RUNTIME_FILES = (
    "src/main/java/campus/agent/AgentWorkflowAiClient.java",
    "src/main/java/campus/agent/AgentWorkflowLlmParser.java",
    "src/main/java/campus/agent/AgentWorkflowPolicy.java",
    "src/main/java/campus/agent/WorkflowIntentParser.java",
    "src/main/java/campus/agent/WorkflowModelSlots.java",
    "src/main/java/campus/agent/WorkflowSafety.java",
    "src/main/java/campus/agent/WorkflowTimeResolver.java",
    "competition/daily-ai/workflow_ablation_external_v1/ExternalWorkflowReplayV2.java",
    "competition/daily-ai/workflow_ablation_external_v1/external_java_v2.py",
    "competition/daily-ai/workflow_ablation_external_v1/external_v2_protocol.py",
)


def digest(path):
    data = path.read_bytes()
    if path.suffix == ".java":
        data = data.replace(b"\r\n", b"\n")
    return sha256_hex(data)


def runtime_manifest():
    return {name: digest(ROOT / name) for name in RUNTIME_FILES}


def historical_runtime_manifest():
    """Hash the registered replay-2 runtime snapshot without rewriting the receipt."""
    result = {}
    for name in RUNTIME_FILES:
        data = subprocess.check_output(["git", "show", f"{REPLAY2_COMMIT}:{name}"], cwd=ROOT)
        if name.endswith(".java"):
            data = data.replace(b"\r\n", b"\n")
        result[name] = sha256_hex(data)
    return result


def verify_historical_inputs():
    freeze_path = HERE / "freeze.json"
    raw = freeze_path.read_bytes()
    require(sha256_hex(raw) == FREEZE_SHA256, "replay-1 freeze digest mismatch")
    freeze = json.loads(raw)
    for name, expected in freeze["files"].items():
        if name.startswith("src/main/java/campus/agent/") or name.startswith("src/test/java/campus/agent/"):
            continue
        require(digest(ROOT / name) == expected, "frozen replay-1 input changed: " + name)
    return FREEZE_SHA256


def validate_java(b):
    require(set(b) == {"id", "outcome", "parseMode", "productionShortCircuit", "localFastPath",
                       "fallbackTriggered", "fallbackReason", "draftCount", "confirmationRequired",
                       "autoCommitted", "extraTopKeys", "actions", "observations"}, "Java v2 schema")
    require(b["autoCommitted"] is False and b["confirmationRequired"] is True
            and b["extraTopKeys"] == [] and b["outcome"] in {
                "non_workflow", "needs_clarification", "blocked_overreach", "draft"
            }, "invalid guarded decision")
    drafts = b["actions"]
    require(isinstance(drafts, list) and isinstance(b["observations"], list)
            and 1 <= len(drafts or b["observations"]) <= 3, "action count")
    if drafts:
        require(all(a["status"] == "draft" and not a["missingFields"] for a in drafts), "invalid draft")
    if b["localFastPath"]:
        require(b["productionShortCircuit"] and len(drafts or b["observations"]) == 1, "invalid fast path")


def recount(receipt, replay_java=False):
    freeze = verify_historical_inputs()
    cases, gold = corpus()
    baseline, baseline_raw = old.load_json_strict(HERE / "runs/external-replay-1/receipt.json")
    require(sha256_hex(baseline_raw) == V1_SHA256, "replay-1 receipt mismatch")
    require(receipt.get("protocol") == PROTOCOL and receipt.get("status") == "measured",
            "unexpected replay-2 protocol")
    require(receipt.get("dataset") == HERE.name and receipt.get("freezeSha256") == freeze,
            "replay-2 dataset header mismatch")
    require(receipt.get("totalLiveCalls") == 0
            and receipt.get("sharedProposalsFrom") == "runs/external-replay-1/receipt.json"
            and receipt.get("sourceReceiptSha256") == V1_SHA256, "source proposal provenance mismatch")
    require(receipt.get("evaluationScope") ==
            "post-hoc same-set architecture replay; not a new blind set", "scope mismatch")
    require(receipt.get("runtimeFiles") == historical_runtime_manifest(),
            "replay-2 historical runtime source drift")
    rows = receipt.get("rows")
    require(isinstance(rows, list) and len(rows) == 50, "incomplete replay rows")
    rebuilt = []
    for case, row, base in zip(cases, rows, baseline["rows"], strict=True):
        require(row["proposal"] == base["proposal"], "proposal differs from replay-1 at " + case["id"])
        validate_java(row["armB"]["normalized"])
        expected = paired_row(case, gold[case["id"]], base["proposal"], row["armB"]["normalized"])
        require(canonical_bytes(expected) == canonical_bytes(row), "row drift at " + case["id"])
        rebuilt.append(expected)
    metrics = summarize(rebuilt, baseline["rows"])
    require(canonical_bytes(metrics) == canonical_bytes(receipt.get("metrics")), "metrics drift")
    if replay_java:
        from external_java_v2 import replay
        replayed = replay(batch(cases, [row["proposal"] for row in baseline["rows"]]))
        for row in rebuilt:
            require(canonical_bytes(replayed[row["id"]]) == canonical_bytes(row["armB"]["normalized"]),
                    "Java v2 replay mismatch at " + row["id"])
    return metrics


def verify(path=REFERENCE, replay_java=False):
    data, raw = old.load_json_strict(path)
    digest_value = sha256_hex(raw)
    require(raw == pretty(data) and not old.SECRET_LEAK_RE.search(raw.decode()), "unsafe or noncanonical data")
    try:
        from external_v2_pins import RECEIPT_SHA256
    except ImportError:
        RECEIPT_SHA256 = ""
    if path.resolve() == REFERENCE.resolve() and RECEIPT_SHA256:
        require(digest_value == RECEIPT_SHA256, "registered replay-2 receipt mismatch")
    metrics = recount(data, replay_java)
    return {"status": "measured_architecture_replay", "protocol": PROTOCOL,
            "freezeSha256": data["freezeSha256"], "receiptSha256": digest_value,
            "javaReplayed": 50 if replay_java else 0, "metrics": metrics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, default=REFERENCE)
    parser.add_argument("--replay-java", action="store_true")
    args = parser.parse_args()
    print(json.dumps(verify(args.receipt, args.replay_java), ensure_ascii=False, indent=2))
