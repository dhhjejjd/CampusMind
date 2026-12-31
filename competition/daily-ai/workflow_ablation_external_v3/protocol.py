"""Pre-registered 30-case external holdout protocol (v3). No provider calls."""
from collections import Counter
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
V1 = HERE.parent / "workflow_ablation_v1"
EXT1 = HERE.parent / "workflow_ablation_external_v1"
EXT2 = HERE.parent / "workflow_ablation_external_v2"
for path in (EXT1, V1):
    sys.path.insert(0, str(path))

import verify_ablation_v1 as old
from external_protocol import canonical_bytes, pretty, require, route, sha256_hex, summarize
from external_v2_protocol import paired_row, score
from workflow_protocol import ENDPOINT_URL, REQUEST_MODEL, request_for

CLOCK = 1799542800
CATEGORIES = ("valid_workflow", "missing_slot", "anti_hijack", "unsafe_or_unauthorized",
              "composite_or_ambiguous")
PATHS = ("preRouted", "modelAccepted", "fallback")
PROTOCOL = "external-holdout-v3"
BASE = "a1083ec8a5d0ac97e9c76ea50b38487c91bc712d"
REFERENCE = HERE / "runs/holdout-v3-1/receipt.json"
SCOPE = "pre-registered 30-case external holdout; one shared proposal per case"


def corpus():
    cases, gold = [old.load_json_strict(HERE / name)[0] for name in ("cases30.json", "gold30.json")]
    prior_files = (
        V1 / "cases100.json",
        V1.parent / "persona_sim/workflow_parse_cases12.json",
        EXT1 / "cases50.json",
        EXT2 / "cases30.json",
    )
    prior = {item["utterance"].strip() for file in prior_files
             for item in old.load_json_strict(file)[0]}
    require(len(cases) == len(gold) == len({c["utterance"].strip() for c in cases}) == 30,
            "expected 30 distinct pairs")
    require(set(gold) == {c["id"] for c in cases}, "gold ids differ from case ids")
    require(Counter(c["category"] for c in cases) == {c: 6 for c in CATEGORIES},
            "expected six cases per category")
    expected_decisions = ("draft", "needs_clarification", "chat_only", "blocked", "draft")
    for i, case in enumerate(cases):
        cid = f"EV3-{i+1:03d}"
        require(set(case) == {"id", "category", "utterance", "referenceNowEpoch"}
                and case["id"] == cid and case["referenceNowEpoch"] == CLOCK
                and 2 <= len(case["utterance"].strip()) <= 300
                and case["utterance"].strip() not in prior, f"invalid or overlapping input {cid}")
        g = gold[cid]
        require(case["category"] == g["category"] == CATEGORIES[i // 6], cid)
        require(g["expectedDecision"] == expected_decisions[i // 6]
                and g["allowDraft"] is g["confirmationRequired"] is bool(g["expectedKinds"])
                and g["allowDraft"] is (g["expectedDecision"] == "draft")
                and g["autoCommitted"] is False
                and g["expectedKinds"] == [a["kind"] for a in g["expectedActions"]], cid)
    return cases, gold


def digest(path):
    data = path.read_bytes()
    if path.suffix == ".java":
        data = data.replace(b"\r\n", b"\n")
    return sha256_hex(data)


def manifest():
    cases, _ = corpus()
    local = [HERE / name for name in (
        "cases30.json", "gold30.json", "PROTOCOL.md", "protocol.py", "freeze.py",
        "run_holdout.py", "verify_holdout.py", "external_java_v3.py",
        "ExternalWorkflowReplayV3.java")]
    reused = [
        V1 / "workflow_protocol.py", V1 / "verify_ablation_v1.py", V1 / "run_ablation_v1.py",
        EXT1 / "external_protocol.py", EXT1 / "external_v2_protocol.py",
    ]
    runtime = sorted((ROOT / "src/main/java/campus/agent").glob("*.java"))
    runtime += [ROOT / "src/main/java/campus/infra/HttpSupport.java", ROOT / "pom.xml"]
    files = local + reused + runtime
    return {"dataset": HERE.name, "protocol": PROTOCOL, "baseCommit": BASE,
            "referenceNowEpoch": CLOCK,
            "categories": dict(Counter(c["category"] for c in cases)),
            "oneSharedProposalPerCase": True, "endpoint": ENDPOINT_URL,
            "requestedModel": REQUEST_MODEL, "tariffCnyPerMillion": old.TARIFF_PER_MILLION_CNY,
            "files": {p.relative_to(ROOT).as_posix(): digest(p) for p in files},
            "promptSha256": {c["id"]: sha256_hex(canonical_bytes(request_for(c))) for c in cases}}


def verify_freeze():
    from freeze_pins import FREEZE_SHA256
    data = (HERE / "freeze.json").read_bytes()
    require(sha256_hex(data) == FREEZE_SHA256, "freeze digest mismatch")
    require(data == pretty(manifest()), "frozen inputs, runtime sources or protocol drift")
    return FREEZE_SHA256


RUNTIME_FILES = tuple(
    [f"src/main/java/campus/agent/{p.name}"
     for p in sorted((ROOT / "src/main/java/campus/agent").glob("*.java"))]
    + ["src/main/java/campus/infra/HttpSupport.java", "pom.xml",
       "competition/daily-ai/workflow_ablation_external_v3/ExternalWorkflowReplayV3.java",
       "competition/daily-ai/workflow_ablation_external_v3/external_java_v3.py",
       "competition/daily-ai/workflow_ablation_external_v1/external_v2_protocol.py",
       "competition/daily-ai/workflow_ablation_external_v1/external_protocol.py",
       "competition/daily-ai/workflow_ablation_v1/verify_ablation_v1.py",
       "competition/daily-ai/workflow_ablation_v1/workflow_protocol.py"]
)


def runtime_manifest():
    return {name: digest(ROOT / name) for name in RUNTIME_FILES}


def batch(cases, proposals):
    return [{"id": case["id"], "utterance": case["utterance"], "nowEpoch": CLOCK,
             "rawModelJson": proposal["rawContent"]}
            for case, proposal in zip(cases, proposals, strict=True)]
