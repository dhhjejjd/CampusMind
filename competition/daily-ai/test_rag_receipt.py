"""Offline archive regressions. No model, credentials or historical source needed."""

import sys
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay_rag as run


class RagReceiptTest(unittest.TestCase):
    def setUp(self):
        self.raw = run.ARCHIVE.read_bytes()
        self.questions = run.QUESTIONS.read_bytes()

    def test_error_is_counted_and_is_only_difference(self):
        summary = run.recount(self.raw, self.questions)
        a, b = summary["rag"], summary["graphrag"]
        self.assertEqual((a["n"], b["n"], a["correct"], b["correct"]), (30, 30, 28, 29))
        self.assertEqual((a["wrong_ids"], b["wrong_ids"]), (["Q20", "Q29"], ["Q20"]))
        self.assertEqual(summary["different_verdicts"], ["Q29"])
        self.assertEqual(summary["both_responded"], 29)
        self.assertEqual(summary["different_valid_verdicts"], [])
        self.assertEqual((a["errors"], b["errors"]), ({"Q29": "HTTPError"}, {}))
        self.assertEqual((a["p95_ms"], b["p95_ms"]), (2718.66, 3044.78))
        self.assertEqual((a["refusal_hits_total"], b["refusal_hits_total"]), ([5, 6], [6, 6]))
        for m in (a, b):
            self.assertEqual(m["citation_hits_total"], [23, 24])
            self.assertEqual(m["refusals_with_citations"], m["refusal_hits_total"][0])

    def test_no_answers_or_free_text_error_payloads(self):
        for pair in json.loads(self.raw)["pairs"]:
            self.assertEqual(set(pair), {"id", "must_abstain", "rag", "graphrag"})
            for mode in run.MODES:
                row = pair[mode]
                self.assertEqual(set(row), {
                    "correct", "citation_traceability", "error", "latency_ms",
                    "citation_refs", "source_count", "response_sha256_prefix16",
                })
                self.assertIn(row["error"], (None, "HTTPError"))
                self.assertRegex(row["response_sha256_prefix16"], r"^[a-f0-9]{16}$")

    def test_altered_aggregate_source_or_question_rejected(self):
        with self.assertRaisesRegex(ValueError, "historical source"):
            run.project(b'{"kind":"live-service-run"}')
        with self.assertRaisesRegex(ValueError, "questions"):
            run.recount(self.raw, self.questions + b" ")
        for edited in (self.raw.replace(b"HTTPError", b""), self.raw.replace(b"Q29", b"Q28")):
            with self.assertRaisesRegex(ValueError, "archived evidence"):
                run.recount(edited, self.questions)


if __name__ == "__main__":
    unittest.main()
