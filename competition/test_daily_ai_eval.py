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


if __name__ == "__main__":
    unittest.main()
