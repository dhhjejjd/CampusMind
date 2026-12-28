"""Offline tests for the twelve-case workflow parse receipt."""
from __future__ import annotations

import copy
import unittest

from run_workflow_parse12 import build_receipt, evaluate, load_cases
from verify_workflow_parse12 import verify


def passing_actual(case):
    expected = case["expected"]
    kind = expected.get("kind")
    slots = copy.deepcopy(expected.get("slots", {}))
    slot_keys = set(slots)
    if expected["status"] == "draft":
        if kind in {"leave", "space"}:
            start = 1_900_000_000
            slots["startsAt"] = start
            slots["endsAt"] = start + expected.get("timestamps", {}).get("durationSeconds", 3600)
            slot_keys.update({"startsAt", "endsAt"})
        if kind == "space":
            slot_keys.update({"query", "purpose", "preferredVenue"})
            slots.setdefault("query", "测试空间需求")
        if kind == "eligibility":
            slots.setdefault("courses", [{"credits": 3, "score": 92}, {"credits": 2, "score": 88}])
            slot_keys.add("courses")
    workflow = None
    workflow_keys = []
    if expected["status"] == "draft":
        workflow = {
            "state": "draft",
            "revision": 1,
            "kind": kind,
            "sourceMode": "deterministic-fallback",
            "selectedVenue": "南教楼" if kind == "space" else None,
            "venuePick": "VenuePick_SouthTeaching" if kind == "space" else None,
            "mapPath": "/map?view=3d&from=%E8%AE%B2%E5%A0%82%E7%BE%A4&dest=%E5%8D%97%E6%95%99%E6%A5%BC"
            if kind == "space" else None,
            "traceTools": ["intent.parse"] if kind == "space" else [],
            "citationIds": ["policy-1"],
        }
        workflow_keys = ["citations", "kind", "result", "revision", "sourceMode", "state", "trace"]
    missing = list(expected.get("missingIncludes", []))
    if kind is None:
        missing = ["kind"]
    actual = {
        "responseKeys": ["confidence", "extractedSlots", "missingFields", "parseMode", "status"],
        "workflowKeys": workflow_keys,
        "parseMode": expected["parseModes"][0],
        "status": expected["status"],
        "kind": kind,
        "missingFields": missing,
        "confidence": 0.9,
        "sourceMode": "deterministic-fallback" if expected["status"] == "draft" else None,
        "slotKeys": sorted(slot_keys),
        "slots": slots,
        "workflow": workflow,
    }
    return actual


def passing_receipt():
    cases = load_cases()
    rows = []
    for case in cases:
        actual = passing_actual(case)
        passed, reasons = evaluate(case, actual)
        if not passed:
            raise AssertionError((case["id"], reasons))
        rows.append({
            "id": case["id"],
            "utteranceSha256": __import__("hashlib").sha256(case["utterance"].encode()).hexdigest(),
            "caseSha256": __import__("run_workflow_parse12").digest(case),
            "httpStatus": 200,
            "latencyMs": 100,
            "actual": actual,
            "passed": passed,
            "failureReasons": reasons,
        })
    return build_receipt(rows, "test-model", "responses")


class WorkflowParseReceiptTests(unittest.TestCase):
    def test_cases_cover_three_workflows_clarification_and_boundary_rejection(self):
        cases = load_cases()
        self.assertEqual(12, len(cases))
        self.assertEqual({"leave", "space", "eligibility"},
                         {row["expected"].get("kind") for row in cases if row["expected"].get("kind")})
        self.assertGreaterEqual(sum(row["expected"]["status"] == "draft" for row in cases), 6)
        self.assertGreaterEqual(sum(row["expected"]["status"] == "needs_clarification" for row in cases), 4)
        self.assertTrue(any("owner" in row["utterance"] for row in cases))

    def test_verifier_recomputes_every_case_and_requires_live_coverage(self):
        receipt = passing_receipt()
        summary = verify(receipt, load_cases())
        self.assertEqual(12, summary["passed"])
        self.assertGreaterEqual(summary["liveLlm"], 10)

    def test_verifier_rejects_injected_field_and_secret_like_content(self):
        cases = load_cases()
        injected = passing_receipt()
        injected["cases"][0]["actual"]["slotKeys"].append("owner")
        with self.assertRaises(ValueError):
            verify(injected, cases)
        leaked = passing_receipt()
        leaked["cases"][0]["actual"]["slots"]["course"] = "sk-" + "x" * 24
        with self.assertRaises(ValueError):
            verify(leaked, cases)


if __name__ == "__main__":
    unittest.main()
