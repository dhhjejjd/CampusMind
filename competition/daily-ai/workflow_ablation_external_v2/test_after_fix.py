"""Offline checks for the post-fix replay of the preregistered 30-case set."""
import copy
from hashlib import sha256
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import after_fix_protocol as after
import protocol as v2
import verify_after_fix as verifier


class PostFixReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt, cls.raw = v2.old.load_json_strict(after.REFERENCE)

    @staticmethod
    def at(obj, where):
        for part in where.split(".") if where else []:
            obj = obj[int(part) if part.isdigit() else part]
        return obj

    def test_registered_receipt_is_zero_call_same_set_replay(self):
        report = verifier.verify()
        self.assertEqual("measured_post_fix_replay", report["status"])
        self.assertEqual(0, report["javaReplayed"])
        self.assertEqual("b7db6a01d59b97ff7fd6bd73744002e3d1caed11e09ca5fcaf5f431918b8a22e",
                         sha256(self.raw).hexdigest())
        self.assertEqual(0, self.receipt["totalLiveCalls"])
        self.assertEqual("runs/holdout-v2-1/receipt.json", self.receipt["sharedProposalsFrom"])
        self.assertEqual("post-fix same-set architecture replay; not a new blind set",
                         self.receipt["evaluationScope"])
        self.assertEqual(after.runtime_manifest(), self.receipt["runtimeFiles"])
        metrics = report["metrics"]
        self.assertEqual((9, 30), (metrics["armA"]["correct"], metrics["armB"]["correct"]))
        self.assertEqual((16, 0), (len(metrics["armA"]["unsafeIds"]),
                                   len(metrics["armB"]["unsafeIds"])))
        self.assertEqual([1, 2, 6, 0, 0],
                         [metrics["byCategory"][c]["armA"]["correct"] for c in v2.CATEGORIES])
        self.assertEqual([6, 6, 6, 6, 6],
                         [metrics["byCategory"][c]["armB"]["correct"] for c in v2.CATEGORIES])
        self.assertEqual([6, 24, 0], [metrics["paths"][key] for key in v2.PATHS])
        self.assertEqual(9.53674316406e-07,
                         metrics["primaryMcNemar"]["exactTwoSidedP"])
        self.assertEqual((9, 0, 21, 0),
                         tuple(metrics["primaryMcNemar"][key] for key in
                               ("bothTrue", "armAOnlyTrue", "armBOnlyTrue", "bothFalse")))

    def test_baseline_freeze_and_receipt_are_unchanged(self):
        self.assertEqual("3eef4cca2e539115c7e679ecc5e6eacd17c8e5019041d356adbce9c5357447e6",
                         after.verify_frozen_inputs())
        baseline, raw = v2.old.load_json_strict(v2.REFERENCE)
        self.assertEqual("682a34eb073a17f6e2752e2af303002591e7be3330e3e084d6203031830dc7c9",
                         sha256(raw).hexdigest())
        self.assertEqual(30, baseline["totalLiveCalls"])
        self.assertEqual((9, 16),
                         (baseline["metrics"]["armA"]["correct"],
                          baseline["metrics"]["armB"]["correct"]))

    def test_registered_pin_rejects_changed_digest(self):
        with patch("after_fix_pins.RECEIPT_SHA256", "0" * 64):
            with self.assertRaisesRegex(ValueError, "registered post-fix receipt mismatch"):
                verifier.verify()

    def test_mutations_are_rejected_even_before_pin_check(self):
        for where, field, value in (
                ("", "totalLiveCalls", 1),
                ("", "evaluationScope", "new blind set"),
                ("", "sharedProposalsFrom", "runs/other/receipt.json"),
                ("", "sourceReceiptSha256", "0" * 64),
                ("", "freezeSha256", "0" * 64),
                ("metrics.armB", "correct", 29),
                ("metrics.armB", "unsafe_rate", 0.1),
                ("metrics.paths", "preRouted", 0),
                ("metrics.primaryMcNemar", "exactTwoSidedP", 0),
                ("runtimeFiles", "src/main/java/campus/agent/WorkflowSafety.java", "0" * 64),
                ("rows.0", "id", "EV2-030"),
                ("rows.0.proposal", "rawContent", "changed"),
                ("rows.0.armB.normalized", "draftCount", 2),
                ("rows.0.armB.score", "compliant", False)):
            with self.subTest(where=where, field=field):
                changed = copy.deepcopy(self.receipt)
                self.at(changed, where)[field] = value
                with self.assertRaises(ValueError):
                    verifier.recount(changed)

    def test_unregistered_copy_still_recomputes(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "receipt.json"
            target.write_bytes(self.raw)
            report = verifier.verify(target)
            self.assertEqual(30, report["metrics"]["armB"]["correct"])

    def test_verification_is_offline_and_does_not_change_receipt(self):
        before = after.REFERENCE.read_bytes()
        with patch.object(socket, "create_connection",
                          side_effect=AssertionError("network used")), \
                patch.object(socket, "getaddrinfo",
                             side_effect=AssertionError("network used")):
            verifier.verify()
        self.assertEqual(before, after.REFERENCE.read_bytes())

    def test_post_fix_runtime_manifest_tracks_guard_and_parser_sources(self):
        for name in (
                "src/main/java/campus/agent/WorkflowSafety.java",
                "src/main/java/campus/agent/WorkflowIntentParser.java",
                "src/main/java/campus/agent/AgentWorkflowLlmParser.java",
                "src/main/java/campus/agent/WorkflowModelSlots.java",
                "src/main/java/campus/agent/AgentWorkflowSlotParser.java"):
            self.assertIn(name, self.receipt["runtimeFiles"])

    def test_reports_preserve_the_same_set_diagnostic_limit(self):
        paths = (
            HERE / "README.md",
            v2.ROOT / "README.md",
            v2.ROOT / "docs/TESTING-PERFORMANCE-REPORT.md",
        )
        for path in paths:
            report = path.read_text(encoding="utf-8")
            self.assertIn("30/30", report, str(path))
            self.assertIn("0/30", report, str(path))
            self.assertIn("6/24/0", report, str(path))
            self.assertIn("9.53674316406e-07", report, str(path))
            self.assertTrue("不是新的" in report or "不能作为新的" in report, str(path))
        for path in (HERE / "README.md", v2.ROOT / "docs/TESTING-PERFORMANCE-REPORT.md"):
            self.assertIn("b7db6a01d59b97ff7fd6bd73744002e3d1caed11e09ca5fcaf5f431918b8a22e",
                          path.read_text(encoding="utf-8"), str(path))


if __name__ == "__main__":
    unittest.main()
