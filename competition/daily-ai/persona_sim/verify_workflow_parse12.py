"""Offline verifier for the twelve-case live workflow parse receipt."""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys

from run_workflow_parse12 import (
    ALLOWED_RESPONSE_KEYS,
    ALLOWED_WORKFLOW_KEYS,
    CASES,
    digest,
    evaluate,
    load_cases,
)

HERE = pathlib.Path(__file__).resolve().parent
RECEIPT = HERE / "workflow_parse12_receipt.json"
SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"(?i)Bearer\s+[A-Za-z0-9._~-]{16,}"),
    re.compile(r"(?i)[\"'](?:api[_-]?key|authorization|token|password)[\"']\s*:"),
)


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def verify(receipt: dict, cases: list[dict]) -> dict:
    require(receipt.get("schemaVersion") == 1, "schema version")
    require(receipt.get("evaluationType") == "automated-live-llm-workflow-parse-regression", "evaluation type")
    require(receipt.get("humanParticipants") == 0, "humanParticipants must stay zero")
    environment = receipt.get("environment") or {}
    require(environment.get("credentialsPersisted") is False, "credentials boundary")
    require(environment.get("rawModelResponsesPersisted") is False, "raw response boundary")
    require(isinstance(environment.get("model"), str) and environment["model"], "model")
    require(environment.get("wireApi") in {"responses", "chat"}, "wire API")
    require("key" not in environment and "endpoint" not in environment, "provider secret or endpoint persisted")
    text = json.dumps(receipt, ensure_ascii=False)
    for pattern in SECRET_PATTERNS:
        require(pattern.search(text) is None, "credential-like receipt content")
    rows = receipt.get("cases")
    require(isinstance(rows, list) and len(rows) == len(cases) == 12, "case count")
    by_id = {row.get("id"): row for row in rows if isinstance(row, dict)}
    require(len(by_id) == 12, "unique receipt cases")
    for case in cases:
        row = by_id.get(case["id"])
        require(row is not None, "missing case")
        require(row.get("caseSha256") == digest(case), "case digest")
        require(row.get("utteranceSha256") == hashlib.sha256(case["utterance"].encode()).hexdigest(),
                "utterance digest")
        require(row.get("httpStatus") == 200, "HTTP status")
        actual = row.get("actual")
        require(isinstance(actual, dict), "actual projection")
        require(set(actual.get("responseKeys") or []).issubset(ALLOWED_RESPONSE_KEYS),
                "unexpected response key")
        require(set(actual.get("workflowKeys") or []).issubset(ALLOWED_WORKFLOW_KEYS),
                "unexpected workflow key")
        require(actual.get("slotKeys") == sorted((actual.get("slots") or {}).keys()),
                "projected slot names mismatch")
        passed, reasons = evaluate(case, actual)
        require(passed, "case failed: " + case["id"] + " " + ",".join(reasons))
        require(row.get("passed") is True and row.get("failureReasons") == [], "stored pass mismatch")
    summary = receipt.get("summary") or {}
    expected_summary = {
        "cases": len(rows),
        "passed": sum(row["passed"] for row in rows),
        "liveLlm": sum(row["actual"].get("parseMode") == "live-llm" for row in rows),
        "deterministicFallback": sum(
            row["actual"].get("parseMode") == "deterministic-parser" for row in rows),
        "drafts": sum(row["actual"].get("status") == "draft" for row in rows),
        "needsClarification": sum(
            row["actual"].get("status") == "needs_clarification" for row in rows),
        "meanLatencyMs": round(sum(row["latencyMs"] for row in rows) / len(rows), 3),
    }
    require(summary == expected_summary, "summary mismatch")
    require(summary["passed"] == 12 and summary["liveLlm"] >= 10, "live regression incomplete")
    require(isinstance(receipt.get("boundary"), str) and "not a human study" in receipt["boundary"],
            "evidence boundary")
    return summary


def main() -> int:
    path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else RECEIPT
    receipt = json.loads(path.read_text("utf8"))
    summary = verify(receipt, load_cases(CASES))
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as failure:
        print("BLOCKED: workflow parse receipt was not verified: " + str(failure), file=sys.stderr)
        raise SystemExit(1)
