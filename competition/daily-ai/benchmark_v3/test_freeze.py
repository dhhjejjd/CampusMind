from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

import freeze

HERE = Path(__file__).resolve().parent
V2 = HERE.parent / "benchmark_v2"


class FreezeV3Test(unittest.TestCase):
    def test_historical_v2_bytes_are_unchanged(self):
        expected = {
            V2 / "freeze.json":
                "2a05160a6e7522dc8535e416f2d001a5dc923c8bc44b564ae801b9fa38fc9112",
            V2 / "runs" / "deepseek-benchmark-v2.json":
                "b58ea6d4b0f94188c547915191c10c11cbd9d4373c91429c42b349611be8250c",
        }
        for path, digest in expected.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_question_and_gold_contract(self):
        rows = freeze.read_clauses()
        documents = json.loads((V2 / "sources.json").read_bytes())
        questions = freeze.read_json("questions60.json")
        gold = freeze.read_json("gold.json")
        freeze.validate(rows, documents, questions, gold)
        self.assertEqual([item["kind"] for item in gold.values()].count("cross"), 30)
        self.assertEqual([item["kind"] for item in gold.values()].count("boundary"), 15)
        self.assertEqual([item["kind"] for item in gold.values()].count("abstain"), 15)

    def test_v3_questions_have_zero_normalized_overlap_with_v2(self):
        old = json.loads((V2 / "questions120.json").read_bytes())
        current = freeze.read_json("questions60.json")
        self.assertFalse({freeze.normalized(row["question"]) for row in old}
                         & {freeze.normalized(row["question"]) for row in current})

    def test_frozen_manifest_exists_and_recomputes(self):
        if not (HERE / "freeze.json").exists():
            self.skipTest("freeze.json is generated after offline review")
        self.assertEqual(freeze.check_inputs(), freeze.manifest())


if __name__ == "__main__":
    unittest.main()
