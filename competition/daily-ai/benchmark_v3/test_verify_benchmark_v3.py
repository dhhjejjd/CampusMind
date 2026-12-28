from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest

from freeze import digest, manifest
from run_benchmark_v3 import ARMS, jobs, prepare
import scoring
from scoring import mcnemar
from verify_benchmark_v3 import DEFAULT_RECEIPT, HERE, VerificationError, load_receipt, verify

import sys
sys.path.insert(0, str(HERE.parent))
from build_graph_index import build
import deepseek_api as api


def synthetic_receipt(index):
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    def stamp(units):
        return (base + timedelta(microseconds=units)).isoformat(timespec="microseconds")
    rows = []
    for sequence, (qid, question, arm) in enumerate(jobs(), 1):
        request, evidence = prepare(index, question, arm)
        raw = '{"refs":[],"values":[]}'
        rows.append({
            "sequence": sequence,
            "id": qid,
            "arm": arm,
            "startedAt": stamp(sequence * 2 - 1),
            "completedAt": stamp(sequence * 2),
            "retrievalUs": 1,
            "selected": evidence["selected"],
            "chains": evidence["chains"],
            "status": 200,
            "model": api.MODEL,
            "ms": 1,
            "raw": raw,
            "responseSha": api.sha(raw.encode()),
            "promptSha": api.sha(api.canon(request)),
            "promptTokens": 2,
            "outputTokens": 1,
            "cacheHit": 0,
            "cacheMiss": 2,
        })
    return {
        "startedAt": stamp(0),
        "completedAt": stamp(362),
        "freeze": digest(HERE / "freeze.json"),
        "model": api.MODEL,
        "endpoint": api.URL,
        "prices": dict(api.TARIFF),
        "protocol": "policy-adaptive-v3",
        "candidateCount": len(index.clauses),
        "costCapCny": 1.5,
        "rows": rows,
    }


class VerifyBenchmarkV3Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = build()
        cls.frozen = manifest()
        cls.receipt = synthetic_receipt(cls.index)
        cls.encoded = api.canon(cls.receipt) + b"\n"

    def checked(self, receipt):
        return verify(receipt, encoded=self.encoded, index=self.index,
                      frozen=self.frozen, actual=self.frozen)

    def test_v3_scorer_wins_legacy_module_name_collision(self):
        self.assertEqual(HERE, Path(scoring.__file__).resolve().parent)
        self.assertIn("candidateWins", mcnemar([(False, True)]))
        self.assertNotIn("graphWins", mcnemar([(False, True)]))

    def assert_tamper(self, mutate, message):
        changed = deepcopy(self.receipt)
        mutate(changed)
        with self.assertRaisesRegex(VerificationError, message):
            self.checked(changed)

    def test_valid_receipt_recomputes_three_arms_and_exact_tests(self):
        report = self.checked(self.receipt)
        self.assertTrue(report["verified"])
        self.assertEqual(report["questions"], 60)
        self.assertEqual(report["calls"], 180)
        for arm in ARMS:
            self.assertEqual(report["arms"][arm]["total"], 60)
            self.assertEqual(report["arms"][arm]["correct"], 15)
            self.assertEqual(report["arms"][arm]["abstainZeroCitation"], 15)
        self.assertEqual(report["mcnemar"]["adaptive_v2_vs_bm25"]["overall"]
                         ["candidateWins"], 0)
        self.assertEqual(report["mcnemar"]["adaptive_v2_vs_graph_v1"]["primary"]
                         ["pTwoSided"], 1.0)
        self.assertEqual(report["promptSha"]["questionsWithThreeDistinctArms"], 54)
        self.assertEqual(report["promptSha"]["pairwiseDifferences"], {
            "graph_v1_vs_bm25": 60,
            "adaptive_v2_vs_graph_v1": 60,
            "adaptive_v2_vs_bm25": 54,
        })
        self.assertEqual(report["promptSha"]["adaptiveV2EqualsBm25Questions"], [
            "v3-042", "v3-048", "v3-050", "v3-051", "v3-052", "v3-053",
        ])

    def test_three_arm_prompt_contract_before_collection(self):
        groups = {}
        for qid, question, arm in jobs():
            request, _ = prepare(self.index, question, arm)
            groups.setdefault(qid, {})[arm] = api.sha(api.canon(request))
        self.assertEqual(len(groups), 60)
        self.assertTrue(all(values["graph_v1"] != values["bm25"]
                            for values in groups.values()))
        self.assertTrue(all(values["adaptive_v2"] != values["graph_v1"]
                            for values in groups.values()))
        gold = json.loads((HERE / "gold.json").read_bytes())
        self.assertTrue(all(
            groups[qid]["adaptive_v2"] != groups[qid]["bm25"]
            for qid, item in gold.items() if item["kind"] == "cross"))

    def test_raw_response_tampering_fails(self):
        self.assert_tamper(lambda value: value["rows"][0].update(raw="{}"),
                           "response mismatch")

    def test_prompt_hash_tampering_fails(self):
        self.assert_tamper(lambda value: value["rows"][0].update(promptSha="0" * 64),
                           "request mismatch")

    def test_candidate_tampering_fails(self):
        self.assert_tamper(lambda value: value["rows"][0]["selected"].reverse(),
                           "candidate mismatch")

    def test_chain_tampering_fails(self):
        def mutate(value):
            row = next(row for row in value["rows"]
                       if row["arm"] in {"graph_v1", "adaptive_v2"} and row["chains"])
            row["chains"][0]["path"].append("fake")
        self.assert_tamper(mutate, "chain mismatch")

    def test_missing_row_fails(self):
        self.assert_tamper(lambda value: value["rows"].pop(), "exactly 180 rows")

    def test_wrong_order_fails(self):
        self.assert_tamper(
            lambda value: value["rows"].__setitem__(1, deepcopy(value["rows"][0])),
            "row 2 order")

    def test_swapped_arm_fails(self):
        self.assert_tamper(lambda value: value["rows"][0].update(arm="graph_v1"),
                           "identity/arm")

    def test_answer_key_injection_fails(self):
        self.assert_tamper(lambda value: value["rows"][0].update(gold={}), "fields")

    def test_timestamp_regression_fails(self):
        def mutate(value):
            value["rows"][2]["startedAt"] = value["rows"][0]["completedAt"]
        self.assert_tamper(mutate, "timestamp order")

    def test_header_tampering_fails(self):
        self.assert_tamper(lambda value: value.update(model="other"), "model mismatch")
        self.assert_tamper(lambda value: value.update(protocol="other"), "protocol mismatch")
        self.assert_tamper(lambda value: value.update(freeze="0" * 64), "freeze digest")
        self.assert_tamper(lambda value: value.update(prices={}), "tariff mismatch")
        self.assert_tamper(lambda value: value.update(costCapCny=2.0), "cost cap")

    def test_request_contains_no_gold_or_question_id(self):
        question = json.loads((HERE / "questions60.json").read_bytes())[0]["question"]
        request, _ = prepare(self.index, question, "adaptive_v2")
        user = json.loads(request["messages"][1]["content"])
        self.assertEqual(set(user), {"question", "sources", "paths"})
        self.assertNotIn("gold", request["messages"][1]["content"])
        self.assertNotIn("v3-001", request["messages"][1]["content"])

    def test_mcnemar_exact_small_sample_boundary(self):
        self.assertAlmostEqual(mcnemar([(False, True)] * 5)["pTwoSided"], 0.0625)
        self.assertAlmostEqual(mcnemar([(False, True)] * 6)["pTwoSided"], 0.03125)
        self.assertTrue(mcnemar([(False, True)] * 6)["significantAdvantage"])
        self.assertFalse(mcnemar([(True, False)] * 6)["significantAdvantage"])

    def test_archived_report_matches_real_receipt_when_present(self):
        if not DEFAULT_RECEIPT.exists():
            self.skipTest("real receipt is collected after freeze")
        receipt, encoded = load_receipt(DEFAULT_RECEIPT)
        report = verify(receipt, encoded=encoded, index=self.index,
                        frozen=self.frozen, actual=self.frozen)
        archived = json.loads(DEFAULT_RECEIPT.with_name(
            DEFAULT_RECEIPT.stem + ".report.json").read_bytes())
        self.assertEqual(archived, report)


if __name__ == "__main__":
    unittest.main()
