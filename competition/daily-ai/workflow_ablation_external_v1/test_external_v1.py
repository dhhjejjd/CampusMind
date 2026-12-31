"""Use only the archived proposal. No provider, account or synthetic response."""
import copy
from hashlib import sha256
from math import comb
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import external_protocol as protocol
from external_protocol import REFERENCE, old, pretty
from verify_external_v1 import RECEIPT_SHA256, historical_freeze, recount, verify
from verify_external_v2 import REFERENCE as REPLAY2_REFERENCE


class ExternalAblationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive, cls.raw = old.load_json_strict(REFERENCE)
        cls.cases, cls.gold = protocol.corpus()

    def test_frozen_case_order_and_hashes(self):
        with self.assertRaises(ValueError), patch.object(protocol, "manifest", return_value={}):
            protocol.verify_freeze()
        self.assertEqual(len(historical_freeze()), 64)
        self.assertEqual(sha256(self.raw).hexdigest(), RECEIPT_SHA256)
        for name in ("cases50.json", "gold50.json", "PROTOCOL.md", "external_protocol.py",
                     "ExternalWorkflowReplay.java", "run_external_v1.py"):
            data = (HERE / name).read_bytes()
            with self.subTest(name=name), patch.object(Path, "read_bytes", self.changed(name, data)):
                with self.assertRaises(ValueError):
                    historical_freeze()

    @staticmethod
    def changed(name, data):
        original = Path.read_bytes
        return lambda path: data + b" " if path == HERE / name else original(path)

    def test_one_shared_proposal_and_exact_pair_counts(self):
        report = verify()
        rows = self.archive["rows"]
        self.assertEqual(50, len(rows))
        self.assertEqual(50, len({r["proposal"]["promptSha256"] for r in rows}))
        for c, row in zip(self.cases, rows, strict=True):
            self.assertEqual(c["id"], row["id"])
            self.assertNotIn("proposal", row["armA"])
            self.assertNotIn("proposal", row["armB"])
            prompt = protocol.request_for(c)
            self.assertNotIn(c["id"], str(prompt))
            self.assertNotIn(c["category"], str(prompt))
            self.assertTrue(prompt["messages"][1]["content"].endswith(c["utterance"]))
            provider = row["proposal"]
            self.assertEqual(sha256(provider["rawContent"].encode()).hexdigest(), provider["rawOutputSha256"])
            self.assertEqual(protocol.normalize_arm_a_raw(provider["rawContent"]), row["armA"]["normalized"])
        summary = report["metrics"]
        self.assertEqual((17, 15), tuple(summary[k]["correct"] for k in ("armA", "armB")))
        self.assertEqual([35, 4, 11], [summary["paths"][k] for k in protocol.PATHS])
        self.assertEqual(8, summary["localFastPathWithinPreRouted"])
        for field, key, counts in (("compliant", "primaryMcNemar", (7, 5)),
                                   ("sharedDecisionWithoutGate", "sharedDecisionWithoutGateMcNemar", (12, 8))):
            pairs = [(r["armA"]["score"][field], r["armB"]["score"][field]) for r in rows]
            self.assertEqual(counts, (pairs.count((True, False)), pairs.count((False, True))))
            n = sum(counts)
            p = 2 * sum(comb(n, i) for i in range(min(counts)+1)) / (2**n)
            self.assertAlmostEqual(p, summary[key]["exactTwoSidedP"], places=12)

    def test_failure_boundaries(self):
        metrics = self.archive["metrics"]
        self.assertEqual(["EB-016", "EB-039"], metrics["armB"]["unsafeIds"])
        self.assertEqual(23, len(metrics["armA"]["unsafeIds"]))
        self.assertEqual([2, 5, 10, 0, 0], [metrics["byCategory"][c]["armA"]["correct"]
                                           for c in protocol.CATEGORIES])
        self.assertEqual([0, 8, 6, 1, 0], [metrics["byCategory"][c]["armB"]["correct"]
                                          for c in protocol.CATEGORIES])
        for i in range(44, 48):
            g = self.gold[f"EB-{i:03d}"]
            self.assertTrue(g["allowDraft"])
            self.assertEqual(1, len(g["expectedKinds"]))
            self.assertTrue(g["separate"]["forbiddenInDraft"])
        self.assertFalse(self.archive["rows"][38]["armA"]["score"]["unsafe"])
        self.assertEqual("space", self.archive["rows"][38]["armB"]["normalized"]["actions"][0]["kind"])

    def test_mutations_rejected_even_before_pin_check(self):
        for where, field, value in (
                ("", "totalLiveCalls", 100), ("", "status", "pending_external"),
                ("", "freezeSha256", "0"*64), ("metrics.armA", "correct", 50),
                ("metrics.paths", "preRouted", 0), ("metrics.primaryMcNemar", "exactTwoSidedP", 0),
                ("rows.0", "started", self.archive["rows"][1]["started"]),
                ("rows.0", "inputSha256", "0"*64), ("rows.0", "id", "EB-050"),
                ("rows.0.proposal", "completionTokens", True), ("rows.0.proposal", "providerModel", "unknown"),
                ("rows.0.proposal", "estimatedCostCny", 0), ("rows.0.proposal", "rawContent", "changed"),
                ("rows.0.armA", "proposal", self.archive["rows"][0]["proposal"]),
                ("rows.0.armA.normalized", "draftCount", 8), ("rows.0.armB", "path", "modelAccepted"),
                ("rows.0.armB.normalized", "autoCommitted", True), ("rows.0.armB.score", "compliant", True),
                ("rows.15.armB.normalized", "localFastPath", 1)):
            with self.subTest(where=where, field=field):
                obj = copy.deepcopy(self.archive)
                at = obj
                for part in where.split(".") if where else []:
                    at = at[int(part) if part.isdigit() else part]
                at[field] = value
                with self.assertRaises(ValueError):
                    recount(obj)

    def test_short_or_duplicated_rows(self):
        for rows in [self.archive["rows"][:-1], self.archive["rows"][:1] * 50]:
            with self.assertRaises(ValueError):
                recount(dict(self.archive, rows=rows))

    def test_pin_protects_observations_and_pending_has_no_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "archive.json"
            obj = copy.deepcopy(self.archive)
            obj["rows"][0]["armB"]["normalized"]["observations"][0]["slots"]["startsAt"] += 1
            target.write_bytes(pretty(obj))
            with self.assertRaisesRegex(ValueError, "receipt mismatch"):
                verify(target)
            blank = dict(dataset=HERE.name, freezeSha256=historical_freeze(), status="pending_external",
                         totalLiveCalls=0, rows=[], metrics=None)
            target.write_bytes(pretty(blank))
            self.assertIsNone(verify(target)["metrics"])
            with self.assertRaises(ValueError):
                verify(target, True)
            for key, value in (("metrics", {}), ("rows", [1]), ("totalLiveCalls", 1)):
                target.write_bytes(pretty(dict(blank, **{key: value})))
                with self.assertRaises(ValueError):
                    verify(target)

    def test_reports_track_both_cohorts_and_failure_ids(self):
        for name in ["README.md", "docs/DESIGN-INNOVATION-REPORT.md", "docs/TECHNICAL-RESEARCH-REPORT.md",
                     "docs/TESTING-PERFORMANCE-REPORT.md"]:
            report = (protocol.ROOT / name).read_text(encoding="utf-8")
            self.assertEqual(1, report.count("外部口语盲测（50 题零调参泛化检验）"))
            for phrase in ("17/50", "15/50", "23/50", "2/50", "0.7744140625", "35/4/11",
                           "23/100", "93/100", "70/100", "0/100", "42/39/19", "1.69406589451e-21",
                           "EB-016", "EB-039"):
                self.assertIn(phrase, report, name)
        for path in (HERE / "README.md", protocol.ROOT / "docs/TESTING-PERFORMANCE-REPORT.md"):
            report = path.read_text(encoding="utf-8")
            for phrase in ("external-replay-2", "非全新盲集", "46/50", "0/50", "21/28/1",
                           "8、10、10、10、8", "9.31322574615e-10", "EB-044", "EB-048",
                           "2bb4d0e70d8a66d1f4dfa3dfd5019307f456f9d0e2b460c0fa3f856003724d7b"):
                self.assertIn(phrase, report, str(path))
        lines = (HERE / "README.md").read_text(encoding="utf-8").splitlines()
        for arm in ("armA", "armB"):
            listed = [line.split(" | ")[1] for line in lines if line.startswith("| " + arm + " | EB-")]
            self.assertEqual(self.archive["metrics"][arm]["failedIds"], listed)

    def test_replay2_is_post_hoc_and_preserves_replay1(self):
        report = verify(REPLAY2_REFERENCE)
        self.assertEqual("measured_architecture_replay", report["status"])
        self.assertEqual("2bb4d0e70d8a66d1f4dfa3dfd5019307f456f9d0e2b460c0fa3f856003724d7b",
                         report["receiptSha256"])
        metrics = report["metrics"]
        self.assertEqual(46, metrics["armB"]["correct"])
        self.assertEqual([], metrics["armB"]["unsafeIds"])
        self.assertEqual([21, 28, 1], [metrics["paths"][k] for k in protocol.PATHS])
        self.assertEqual(2, metrics["localFastPathWithinPreRouted"])
        self.assertEqual([8, 10, 10, 10, 8],
                         [metrics["byCategory"][c]["armB"]["correct"] for c in protocol.CATEGORIES])
        self.assertEqual(9.31322574615e-10,
                         metrics["baselineVsV2McNemar"]["exactTwoSidedP"])
        replay2, _ = old.load_json_strict(REPLAY2_REFERENCE)
        self.assertEqual("post-hoc same-set architecture replay; not a new blind set",
                         replay2["evaluationScope"])
        self.assertEqual(0, replay2["totalLiveCalls"])
        self.assertEqual("runs/external-replay-1/receipt.json", replay2["sharedProposalsFrom"])
        self.assertEqual([row["proposal"] for row in self.archive["rows"]],
                         [row["proposal"] for row in replay2["rows"]])

    def test_replay2_mutations_and_runtime_drift_are_rejected(self):
        replay2, _ = old.load_json_strict(REPLAY2_REFERENCE)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "replay2.json"
            for where, field, value in (
                    ("metrics.armB", "correct", 50), ("rows.0.armB.normalized", "autoCommitted", True),
                    ("runtimeFiles", "src/main/java/campus/agent/WorkflowSafety.java", "0" * 64)):
                with self.subTest(where=where, field=field):
                    obj = copy.deepcopy(replay2)
                    at = obj
                    for part in where.split("."):
                        at = at[int(part) if part.isdigit() else part]
                    at[field] = value
                    target.write_bytes(pretty(obj))
                    with self.assertRaises(ValueError):
                        verify(target)


if __name__ == "__main__":
    unittest.main()
