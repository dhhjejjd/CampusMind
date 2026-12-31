"""Shared manifest for the post-fix same-set replay; no provider calls."""
import json
from pathlib import Path

import protocol as frozen
from freeze_pins import FREEZE_SHA256
from protocol import HERE, ROOT, sha256_hex

PROTOCOL = "external-holdout-v2-after-fix"
REFERENCE = HERE / "runs/holdout-v2-after-fix/receipt.json"
RUNTIME_FILES = (
    "src/main/java/campus/agent/AgentWorkflowAiClient.java",
    "src/main/java/campus/agent/AgentWorkflowLlmParser.java",
    "src/main/java/campus/agent/AgentWorkflowPolicy.java",
    "src/main/java/campus/agent/WorkflowIntentParser.java",
    "src/main/java/campus/agent/WorkflowModelSlots.java",
    "src/main/java/campus/agent/WorkflowSafety.java",
    "src/main/java/campus/agent/WorkflowTimeResolver.java",
    "src/main/java/campus/agent/AgentWorkflowUtteranceParser.java",
    "src/main/java/campus/agent/AgentWorkflowSlotParser.java",
    "src/main/java/campus/infra/HttpSupport.java",
    "pom.xml",
    "competition/daily-ai/workflow_ablation_external_v2/ExternalWorkflowReplayAfterFix.java",
    "competition/daily-ai/workflow_ablation_external_v2/external_java_after_fix.py",
)

RUNTIME_PREFIXES = (
    "src/main/java/campus/agent/",
    "src/main/java/campus/infra/HttpSupport.java",
    "pom.xml",
)


def digest(path: Path) -> str:
    data = path.read_bytes()
    if path.suffix == ".java":
        data = data.replace(b"\r\n", b"\n")
    return sha256_hex(data)


def runtime_manifest() -> dict[str, str]:
    return {name: digest(ROOT / name) for name in RUNTIME_FILES}


def verify_frozen_inputs() -> str:
    """Verify the preregistered dataset and old protocol while allowing production refactors."""
    raw = (HERE / "freeze.json").read_bytes()
    frozen.require(sha256_hex(raw) == FREEZE_SHA256, "freeze digest mismatch")
    expected = json.loads(raw)
    current = frozen.manifest()
    for manifest in (expected, current):
        manifest["files"] = {
            name: value for name, value in manifest["files"].items()
            if not name.startswith(RUNTIME_PREFIXES)
        }
    frozen.require(current == expected, "preregistered inputs or protocol drift")
    return FREEZE_SHA256
