from __future__ import annotations

from copy import deepcopy
import json
import unittest

from build_graph_index import build
from freeze import digest
from run_benchmark_v2 import jobs, prepare
from scoring import mcnemar
from verify_frozen_baseline import archived_manifest, check_archived_inputs
from verify_benchmark_v2 import DEFAULT_RECEIPT, HERE, VerificationError, load_receipt, verify

import sys
sys.path.insert(0, str(HERE.parent))
import deepseek_api as api


def synthetic_receipt(index):
    rows = []
    for sequence, (qid, question, arm) in enumerate(jobs(), 1):
        request, evidence = prepare(index, question, arm)
        raw = '{"refs":[],"values":[]}'
        rows.append({
            "sequence": sequence,
            "id": qid,
            "arm": arm,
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
        "startedAt": "2026-01-01T00:00:00+00:00",
        "completedAt": "2026-01-01T00:00:01+00:00",
        "freeze": digest(HERE / "freeze.json"),
        "model": api.MODEL,
        "endpoint": api.URL,
        "prices": dict(api.TARIFF),
        "protocol": "policy-paired-v2",
        "candidateCount": len(index.clauses),
        "rows": rows,
    }


class VerifyBenchmarkV2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = build()
        cls.frozen = check_archived_inputs()
        cls.actual = archived_manifest()
        cls.receipt = synthetic_receipt(cls.index)
        cls.encoded = api.canon(cls.receipt) + b"\n"

    def checked(self, receipt):
        return verify(receipt, encoded=self.encoded, index=self.index,
                      frozen=self.frozen, actual=self.actual)

    def assert_tamper(self, mutate, message):
        changed = deepcopy(self.receipt)
        mutate(changed)
        with self.assertRaisesRegex(VerificationError, message):
            self.checked(changed)

    def test_valid_receipt_is_recomputed_and_paired(self):
        report = self.checked(self.receipt)
        self.assertTrue(report["verified"])
        self.assertEqual(report["questions"], 120)
        self.assertEqual(report["calls"], 240)
        self.assertEqual(report["arms"]["rag"]["total"], 120)
        self.assertEqual(report["arms"]["graph"]["total"], 120)
        self.assertEqual(report["mcnemar"]["overall"]["graphWins"], 0)
        self.assertEqual(report["mcnemar"]["overall"]["graphLosses"], 0)
        self.assertEqual(report["mcnemar"]["overall"]["pTwoSided"], 1.0)
        self.assertEqual(report["mcnemar"]["primaryKind"], "cross")

    def test_archived_report_matches_real_receipt(self):
        receipt, encoded = load_receipt(DEFAULT_RECEIPT)
        report = verify(receipt, encoded=encoded, index=self.index,
                        frozen=self.frozen, actual=self.actual)
        archived = json.loads((DEFAULT_RECEIPT.with_name(
            DEFAULT_RECEIPT.stem + ".report.json")).read_bytes())
        self.assertEqual(archived, report)

    def test_raw_response_tampering_fails(self):
        self.assert_tamper(lambda value: value["rows"][0].update(raw="{}"), "response mismatch")

    def test_prompt_hash_tampering_fails(self):
        self.assert_tamper(lambda value: value["rows"][0].update(promptSha="0" * 64),
                           "request mismatch")

    def test_candidate_tampering_fails(self):
        self.assert_tamper(lambda value: value["rows"][0]["selected"].reverse(),
                           "candidate mismatch")

    def test_chain_tampering_fails(self):
        def mutate(value):
            row = next(row for row in value["rows"] if row["arm"] == "graph")
            row["chains"][0]["path"].append("fake")
        self.assert_tamper(mutate, "chain mismatch")

    def test_missing_row_fails(self):
        self.assert_tamper(lambda value: value["rows"].pop(), "exactly 240 rows")

    def test_duplicate_or_wrong_order_fails(self):
        self.assert_tamper(lambda value: value["rows"].__setitem__(1, deepcopy(value["rows"][0])),
                           "row 2 order")

    def test_swapped_arms_fails(self):
        self.assert_tamper(lambda value: value["rows"][0].update(arm="graph"),
                           "identity/arm")

    def test_answer_key_injection_fails(self):
        self.assert_tamper(lambda value: value["rows"][0].update(gold={}), "fields")

    def test_header_identity_tampering_fails(self):
        self.assert_tamper(lambda value: value.update(model="other"), "model mismatch")
        self.assert_tamper(lambda value: value.update(protocol="other"), "protocol mismatch")
        self.assert_tamper(lambda value: value.update(freeze="0" * 64), "freeze digest")
        self.assert_tamper(lambda value: value.update(prices={}), "tariff mismatch")

    def test_request_contains_no_gold_metadata(self):
        question = json.loads((HERE / "questions120.json").read_bytes())[0]["question"]
        request, _ = prepare(self.index, question, "graph")
        user = json.loads(request["messages"][1]["content"])
        self.assertEqual(set(user), {"question", "sources", "paths"})
        self.assertNotIn("gold", request["messages"][1]["content"])
        self.assertNotIn("case-001", request["messages"][1]["content"])

    def test_mcnemar_small_sample_boundary(self):
        self.assertAlmostEqual(mcnemar([(False, True)] * 5)["pTwoSided"], 0.0625)
        self.assertAlmostEqual(mcnemar([(False, True)] * 6)["pTwoSided"], 0.03125)
        self.assertTrue(mcnemar([(False, True)] * 6)["significantAdvantage"])
        self.assertFalse(mcnemar([(True, False)] * 6)["significantAdvantage"])


if __name__ == "__main__":
    unittest.main()
