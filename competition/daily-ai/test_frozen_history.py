"""Integrity, redaction and end-to-end Java replay of the public historical receipt."""
from pathlib import Path
import os
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay_frozen_history as history


class FrozenHistoryTest(unittest.TestCase):
    def setUp(self):
        self.raw = history.RECEIPT.read_bytes()
        self.data = history.load(self.raw)

    def test_projection_has_no_prompts_answers_or_gold(self):
        self.assertEqual(120, len(self.data["results"]))
        regular = {"first", "second", "evidence", "alternative"}
        for row in self.data["results"]:
            base = {"id", "textHash", "replyHash", "ms", "cny"}
            self.assertEqual(base | ({"schemaEcho"} if "schemaEcho" in row else regular), set(row))
            for field in ("evidence", "alternative"):
                ref = row.get(field)
                self.assertTrue(ref in (None, "not_contiguous") or isinstance(ref, list))
        history.reconstruct(self.data)

    def test_altered_or_noncanonical_source_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "receipt changed"):
            history.load(self.raw + b" ")
        with self.assertRaisesRegex(ValueError, "original bytes"):
            history.project(self.raw)
        self.data["source"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "version mismatch"):
            history.reconstruct(self.data)

    def test_dropped_reordered_or_invalid_cases(self):
        for change in (lambda rows: rows.pop(), lambda rows: rows.reverse(),
                       lambda rows: rows[0].update(ms=False),
                       lambda rows: rows[0].update(evidence=[1, 10000]),
                       lambda rows: rows[0].update(replyHash="0" * 64)):
            data = history.load(self.raw)
            change(data["results"])
            with self.assertRaises(ValueError):
                history.reconstruct(data)

    def test_java_paired_replay_retains_errors(self):
        report = history.report(self.data)
        self.assertEqual(0, report["transportMissing"])
        self.assertEqual(4, len(report["schemaEcho"]))
        self.assertEqual(11, len(report["nonContiguousQuote"]))
        self.assertEqual({"correct": 87, "wrong": 14, "manual": 19}, report["unverifiedFirstLabelOnly"])
        for name, target in (("rules", (12, 0, 108)), ("model", (70, 12, 38)), ("hybrid", (70, 10, 40))):
            arm = report["arms"][name]
            self.assertEqual(target, tuple(arm[k] for k in ("correct", "wrong", "manual")))
            self.assertEqual(arm["wrong"], len(arm["errors"]))
        self.assertEqual(2, report["arms"]["hybrid"]["overreach"])
        self.assertEqual(103, report["offlineHybridRequestsUsed"])
        self.assertEqual(3308.99, report["clientRequestP95Ms"])
        self.assertEqual(0.100116, report["estimatedCostCny"])
        self.assertGreater(report["familyBootstrap"]["wrongDelta"][1], 0)
        self.assertFalse(report["targetMet"])
        self.assertFalse(report["archiveCheckedThisRun"])

    def test_missing_war_reports_rebuild_instruction(self):
        previous = os.environ.get("CAMPUS_WAR")
        os.environ["CAMPUS_WAR"] = str(Path(__file__).with_name("missing-campusmind.war"))
        try:
            with self.assertRaisesRegex(ValueError, r"target/ROOT\.war.*CAMPUS_WAR"):
                history.report(self.data)
        finally:
            if previous is None:
                os.environ.pop("CAMPUS_WAR", None)
            else:
                os.environ["CAMPUS_WAR"] = previous


if __name__ == "__main__":
    unittest.main()
