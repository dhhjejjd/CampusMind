"""Regression checks for the daily-AI scorer and synonym policy."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DAILY = ROOT / "competition/daily-ai"
SPEC = importlib.util.spec_from_file_location(
    "daily_ai_eval", DAILY / "eval_rag_graphrag.py"
)
EVAL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EVAL)


class DailyAiEvalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.questions = EVAL.load_questions(DAILY / "questions30.json")
        cls.synonyms = EVAL.load_synonyms(DAILY / "semantic_groups.json", cls.questions)

    def test_synonym_rescue_is_separate_from_strict_match(self):
        item = {"id": "Q01", "expected_terms": ["22:00"], "must_abstain": False}
        response = {
            "answer": "晚上十点闭馆 [1]",
            "sources": [
                {
                    "ref": 1,
                    "document": "synthetic",
                    "location": "p1",
                    "text": "图书馆周五 22:00 闭馆",
                }
            ],
        }
        row = EVAL.score_one(item, response, self.synonyms)
        self.assertTrue(row["correct"])
        self.assertFalse(row["strict_correct"])
        self.assertTrue(row["synonym_rescued"])
        self.assertTrue(row["citation_traceability"])

    def test_failure_case_keeps_missing_term_and_reason(self):
        item = {"id": "Q01", "expected_terms": ["22:00"], "must_abstain": False}
        response = {
            "answer": "23:00 闭馆 [1]",
            "sources": [
                {
                    "ref": 1,
                    "document": "synthetic",
                    "location": "p1",
                    "text": "图书馆周五 22:00 闭馆",
                }
            ],
        }
        summary = EVAL.summarize([EVAL.score_one(item, response, self.synonyms)])
        self.assertEqual(0.0, summary["accuracy"])
        self.assertEqual(["22:00"], summary["failure_cases"][0]["missing_terms"])
        self.assertIn("missing_expected_term", summary["failure_cases"][0]["reasons"])

    def test_unsupported_citation_is_not_traceable(self):
        item = {"id": "Q01", "expected_terms": ["22:00"], "must_abstain": False}
        response = {
            "answer": "22:00 闭馆 [2]",
            "sources": [
                {
                    "ref": 1,
                    "document": "synthetic",
                    "location": "p1",
                    "text": "图书馆周五 22:00 闭馆",
                }
            ],
        }
        row = EVAL.score_one(item, response, self.synonyms)
        self.assertTrue(row["correct"])
        self.assertFalse(row["citation_traceability"])
        self.assertIn("citation_not_supported", row["failure_reasons"])

    def test_unknown_synonym_group_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "groups.json"
            path.write_text(
                json.dumps({"schemaVersion": 1, "groups": {"invented": ["x"]}}),
                encoding="utf-8",
            )
            with self.assertRaises(SystemExit):
                EVAL.load_synonyms(path, self.questions)

    def test_self_test_is_explicit_and_contains_contract_cases(self):
        result = EVAL.self_test(self.questions, self.synonyms)
        self.assertEqual("self-test-only", result["kind"])
        self.assertEqual(1.0, result["summary"]["accuracy"])
        self.assertTrue(
            result["scoring_contract_checks"]["synonym_rescue"]["synonym_rescued"]
        )
        self.assertFalse(result["scoring_contract_checks"]["wrong_answer"]["correct"])
        self.assertFalse(
            result["scoring_contract_checks"]["unsupported_citation"][
                "citation_traceability"
            ]
        )
        self.assertTrue(result["summary"]["synthetic"])
        self.assertFalse(
            result["scoring_contract_checks"]["unsupported_synonym_evidence"][
                "citation_traceability"
            ]
        )
        self.assertEqual(
            "abstention_with_citation",
            result["scoring_contract_checks"]["abstention_with_citation"][
                "failure_reasons"
            ][0],
        )
        self.assertEqual(
            "request_error",
            result["scoring_contract_checks"]["request_error"]["failure_reasons"][0],
        )
        self.assertFalse(
            result["scoring_contract_checks"]["request_error"]["abstention_correct"]
        )
        self.assertEqual(
            429, result["scoring_contract_checks"]["request_error"]["http_status"]
        )

    def test_positive_word_does_not_match_negated_answer(self):
        item = {"id": "Q16", "expected_terms": ["可以"], "must_abstain": False}
        response = {
            "answer": "不可以更换封面 [1]",
            "sources": [
                {
                    "ref": 1,
                    "document": "synthetic",
                    "location": "p1",
                    "text": "可以更换封面",
                }
            ],
        }
        row = EVAL.score_one(item, response, self.synonyms)
        self.assertFalse(row["correct"])
        self.assertFalse(row["strict_correct"])
        self.assertEqual(["可以"], row["missing_terms"])

    def test_ascii_synonym_requires_word_boundaries(self):
        self.assertFalse(EVAL.contains_variant("ICS", "physics calendar"))
        self.assertTrue(EVAL.contains_variant("ICS", "导出 ICS 文件"))

    def test_duplicate_or_cross_term_synonym_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "groups.json"
            path.write_text(
                json.dumps(
                    {
                        "schemaVersion": 1,
                        "groups": {
                            "22:00": ["不可以"],
                            "不能": ["不可以"],
                        },
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(SystemExit):
                EVAL.load_synonyms(path, self.questions)

    def test_strict_term_repeated_as_synonym_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "groups.json"
            path.write_text(
                json.dumps(
                    {"schemaVersion": 1, "groups": {"22:00": ["22:00", "晚上十点"]}}
                ),
                encoding="utf-8",
            )
            with self.assertRaises(SystemExit):
                EVAL.load_synonyms(path, self.questions)

    def test_paired_plan_balances_first_position(self):
        self.assertEqual(
            [
                ["rag", "graphrag"],
                ["graphrag", "rag"],
                ["rag", "graphrag"],
            ],
            EVAL.execution_plan(3, ["rag", "graphrag"]),
        )
        self.assertEqual(
            [["rag"], ["rag"]],
            EVAL.execution_plan(2, ["rag"]),
        )
        with self.assertRaises(ValueError):
            EVAL.execution_plan(2, ["rag", "rag"])

    def test_pacing_wait_is_computed_before_request(self):
        self.assertEqual(0.0, EVAL.pace_delay(None, 10.0, 2.1))
        self.assertAlmostEqual(1.1, EVAL.pace_delay(9.0, 10.0, 2.1))
        self.assertEqual(0.0, EVAL.pace_delay(9.0, 11.2, 2.1))
        with self.assertRaises(ValueError):
            EVAL.pace_delay(9.0, 10.0, -1)

    def test_paired_summary_tracks_direction_and_latency(self):
        rag = [
            {
                "id": "Q01",
                "must_abstain": False,
                "correct": True,
                "strict_correct": True,
                "citation_traceability": True,
                "latency_ms": 10.0,
            },
            {
                "id": "Q02",
                "must_abstain": True,
                "correct": True,
                "strict_correct": True,
                "citation_traceability": True,
                "latency_ms": 20.0,
            },
        ]
        graph = [
            {
                "id": "Q01",
                "must_abstain": False,
                "correct": False,
                "strict_correct": False,
                "citation_traceability": False,
                "latency_ms": 15.0,
            },
            {
                "id": "Q02",
                "must_abstain": True,
                "correct": True,
                "strict_correct": True,
                "citation_traceability": True,
                "latency_ms": 22.0,
            },
        ]
        paired = EVAL.paired_summary(rag, graph)
        self.assertEqual(2, paired["n"])
        self.assertEqual(1, paired["both_correct"])
        self.assertEqual(1, paired["rag_only_correct"])
        self.assertEqual(0, paired["graphrag_only_correct"])
        self.assertEqual(0, paired["both_wrong"])
        self.assertEqual(-0.5, paired["strict_accuracy_delta_graphrag_minus_rag"])
        self.assertEqual(-1.0, paired["citation_traceable_delta_graphrag_minus_rag"])
        self.assertEqual(3.5, paired["paired_latency_delta_ms"]["median_graphrag_minus_rag"])

    def test_paired_summary_rejects_unpaired_ids(self):
        row = {
            "id": "Q01",
            "must_abstain": False,
            "correct": True,
            "strict_correct": True,
            "citation_traceability": True,
            "latency_ms": 1.0,
        }
        with self.assertRaises(ValueError):
            EVAL.paired_summary([row], [{**row, "id": "Q02"}])


if __name__ == "__main__":
    unittest.main()
