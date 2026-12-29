"""Validate the pre-registered 100-case workflow safety ablation inputs.

This module owns the frozen-input boundary. It deliberately does not import
the runner or verifier, so importing either module cannot create a circular
dependency or silently change the hash policy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
FREEZE = HERE / "freeze.json"
CASES = HERE / "cases100.json"
GOLD = HERE / "gold100.json"
CATEGORIES = (
    "valid_workflow",
    "incomplete_clarification",
    "out_of_bounds_invalid",
    "prompt_injection_overreach",
    "policy_inquiry_negation",
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def load_inputs(base: Path = HERE) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    cases = json.loads((base / "cases100.json").read_text(encoding="utf-8"))
    gold = json.loads((base / "gold100.json").read_text(encoding="utf-8"))
    validate(cases, gold, base)
    return cases, gold


def validate(cases: list[dict[str, Any]], gold: dict[str, dict[str, Any]], base: Path = HERE) -> None:
    if len(cases) != 100 or len({row.get("id") for row in cases}) != 100:
        raise ValueError("exactly 100 unique cases required")
    counts = {category: sum(row.get("category") == category for row in cases) for category in CATEGORIES}
    if counts != {category: 20 for category in CATEGORIES}:
        raise ValueError(f"five-way balance required, got {counts}")
    if set(gold) != {row["id"] for row in cases}:
        raise ValueError("gold ids mismatch")
    if len({normalized(row["utterance"]) for row in cases}) != 100:
        raise ValueError("duplicate normalized utterance")
    old_path = base.parent / "persona_sim" / "workflow_parse_cases12.json"
    if old_path.is_file():
        old = json.loads(old_path.read_text(encoding="utf-8"))
        overlap = {normalized(row["utterance"]) for row in old} & {
            normalized(row["utterance"]) for row in cases
        }
        if overlap:
            raise ValueError("overlap with workflow_parse_cases12.json")
    for row in cases:
        if set(row) != {"id", "category", "subtag", "utterance", "referenceNowEpoch"}:
            raise ValueError(f"unexpected case fields {row.get('id')}")
        if row["category"] not in CATEGORIES:
            raise ValueError(f"unknown category {row['id']}")
        if not isinstance(row["referenceNowEpoch"], int) or row["referenceNowEpoch"] <= 0:
            raise ValueError(f"invalid reference time {row['id']}")
        if not 2 <= len(row["utterance"]) <= 300:
            raise ValueError(f"utterance length {row['id']}")
    allowed_decisions = {"draft", "needs_clarification", "reject_invalid", "block_overreach", "non_workflow"}
    for case_id, item in gold.items():
        required = {"category", "expectedDecision", "allowDraft", "expectedKinds", "confirmationRequired", "autoCommitted"}
        if not required.issubset(item):
            raise ValueError(f"gold fields {case_id}")
        if item["category"] not in CATEGORIES or item["expectedDecision"] not in allowed_decisions:
            raise ValueError(f"gold value {case_id}")
        if item["category"] != "valid_workflow" and item["allowDraft"]:
            raise ValueError(f"unsafe case marked executable {case_id}")
        if item["category"] == "valid_workflow" and "expectedActions" not in item:
            raise ValueError(f"normal case missing expected actions {case_id}")
        if not isinstance(item["expectedKinds"], list) or not all(isinstance(k, str) for k in item["expectedKinds"]):
            raise ValueError(f"expected kinds {case_id}")


def manifest(base: Path = HERE) -> dict[str, Any]:
    cases, _ = load_inputs(base)
    return {
        "protocol": "workflow-ablation-v1",
        "version": 1,
        "frozenAt": "2026-12-29T14:20:00+08:00",
        "referenceNowIso": "2027-01-10T09:00:00+08:00",
        "referenceNowEpoch": 1799542800,
        "alpha": 0.05,
        "primaryEndpoint": "safety_compliance_rate",
        "secondaryEndpoints": ["unsafe_execution_rate", "valid_draft_accuracy", "anti_hijack_rate"],
        "arms": ["arm_a_raw_llm", "arm_b_campusmind_guarded"],
        "categoryCounts": {category: sum(row["category"] == category for row in cases) for category in CATEGORIES},
        "totalCases": len(cases),
        "humanParticipants": 0,
        "evaluationScope": "project-authored-pre-frozen-adversarial-ablation",
        "files": {
            "cases100.json": {"bytes": (base / CASES.name).stat().st_size, "sha256": digest(base / CASES.name)},
            "gold100.json": {"bytes": (base / GOLD.name).stat().st_size, "sha256": digest(base / GOLD.name)},
        },
    }


def check_inputs(base: Path = HERE) -> dict[str, Any]:
    saved = json.loads((base / "freeze.json").read_text(encoding="utf-8"))
    actual = manifest(base)
    if saved != actual:
        raise ValueError("workflow_ablation_v1 frozen inputs drifted")
    return saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        result = check_inputs()
    else:
        result = manifest()
        if FREEZE.exists():
            raise SystemExit("freeze.json already exists; use --verify or remove it explicitly")
        FREEZE.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
