"""Run python -B -m unittest discover -s lab -p diagnosis201_test.py -v"""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import diagnosis201 as d


class Evaluation(unittest.TestCase):
    def setUp(self):
        self.frozen, self.observed = d.example()
        self.left, self.right, self.tie = self.frozen.values()
        self.rows = self.observed["rows"]
        self.key = next(iter(self.rows))
        self.row = self.rows[self.key]

    def report(self):
        return d.report(self.frozen, self.observed, self.observed["sha256"])

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["diagnosis201.py", *map(str, args)]), redirect_stdout(out), redirect_stderr(err):
            code = d.main()
        return code, out.getvalue(), err.getvalue()

    def test_empty_and_no_input(self):
        for args in [[], ["report"]]:
            code, out, _ = self.cli(*args)
            self.assertEqual((code, json.loads(out)), (0, d.EMPTY))
        self.left["labels"].clear()
        self.right["labels"].clear()
        self.frozen["decision"] = None
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "unused")
            self.assertEqual(d.freeze(self.frozen, path), d.EMPTY)
            self.assertFalse(path.exists())

    def test_commitment_cli_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b, c, dest, result = [Path(tmp, k + ".json") for k in "abcdr"]
            for path, data in [(a, self.left), (b, self.right), (c, self.tie), (result, self.observed)]:
                path.write_text(json.dumps(data), encoding="utf8")
            args = ("freeze", a, b, dest, "--decision", c)
            code, out, _ = self.cli(*args)
            self.assertEqual(code, 0)
            pin = json.loads(out)["sha256"]
            self.assertNotIn(self.key, out)
            self.assertEqual(self.cli(*args)[0], 1)
            self.assertEqual(self.cli("report", dest, result)[0], 1)
            self.assertEqual(self.cli("report", dest, result, "--pin", "0" * 64)[0], 1)
            code, out, _ = self.cli("report", dest, result, "--pin", pin)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out), self.report())
            self.assertNotIn(self.key, out)
            self.assertNotIn(self.left["reviewer"], out)
            self.tie["labels"][self.key] = "other"
            dest.write_text(json.dumps(self.frozen), encoding="utf8")
            self.assertEqual(self.cli("report", dest, result, "--pin", pin)[0], 1)

    def test_duplicate_keys_and_redacted_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "private.json")
            path.write_text('{"private": 1, "private": 2}', encoding="utf8")
            with self.assertRaises(ValueError):
                d.load(path)
            code, out, err = self.cli("report", path, path, "--pin", "test")
            self.assertEqual((code, out), (1, ""))
            self.assertNotIn("private", err)

    def test_independent_sheets(self):
        for attr, value in [("authorized", False), ("blind", 1), ("manifest", "f" * 64),
                            ("reviewer", self.left["reviewer"]), ("source", "HOLDOUT"),
                            ("labels", {}), ("text", "blocked")]:
            bad = dict(self.frozen, right={**self.right, attr: value})
            with self.subTest(attr=attr), self.assertRaises(ValueError):
                d.validate(bad)
        for decision in [None, dict(self.tie, labels={}), dict(self.tie, labels=self.left["labels"]),
                         dict(self.tie, reviewer=self.right["reviewer"])]:
            with self.assertRaises(ValueError):
                d.validate(dict(self.frozen, decision=decision))
        same = dict(self.frozen, right=dict(self.right, labels=self.left["labels"]), decision=None)
        self.assertEqual(d.validate(same)[1], set())
        with self.assertRaises(ValueError):
            d.validate({k: dict(v, source="HOLDOUT") for k, v in self.frozen.items()})

    def test_paired_measures_and_charges(self):
        report = self.report()
        self.assertEqual((report["status"], report["agreement"]["rate"]), ("SIMULATION", .9))
        self.assertEqual(report["policy"], "SUGGEST_ONLY")
        paths = report["paths"]
        for path, counts in zip(d.PATHS, [(40, 60, 0), (60, 40, 0), (80, 10, 10)]):
            self.assertEqual(tuple(paths[path][k]["numerator"] for k in ("correct", "wrong", "abstain")), counts)
        self.assertAlmostEqual(paths["contrast"]["precision"]["rate"], 8 / 9)
        self.assertAlmostEqual(paths["manual"]["wrong"]["ci95"][0], .50200258679)
        delta = report["paired"]["contrast_minus_direct"]
        self.assertEqual(delta["wrong"]["difference"], -.3)
        self.assertEqual(delta["wrong"]["losses"], 30)
        self.assertLess(delta["wrong"]["ci95"][0], -.3)
        self.assertGreater(delta["wrong"]["ci95"][1], -.3)
        self.assertEqual(delta["extra_ms"]["p95"], 450)
        self.assertEqual(delta["extra_micro_cny"], 0)
        self.assertEqual(report["shared"]["total_micro_cny"], 12000)
        self.row.update(mode="rule", micro_cny=None)
        self.assertIsNone(self.report()["shared"]["total_micro_cny"])

    def test_other_and_abstention(self):
        self.tie["labels"][self.key] = "other"
        self.observed["sha256"] = d.digest(self.frozen)
        for row in self.rows.values():
            row.update(first="other", yes="", no="", mode="manual", reply="skip", extra_ms=0,
                       calls=0, micro_cny=0)
        paths = self.report()["paths"]
        self.assertEqual(paths["direct"]["abstain"]["rate"], 1)
        self.assertEqual(paths["contrast"]["wrong"]["rate"], 0)
        self.assertIsNone(paths["direct"]["precision"]["ci95"])
        self.assertIsNone(paths["contrast"]["precision"]["rate"])
        self.assertEqual(paths["manual"]["wrong"]["numerator"], 60)

    def test_branch_order_and_invalid_observations(self):
        for yes, no in d.BRANCHES:
            row = dict(self.row, first=no, yes=yes, no=no, reply="yes", mode="rule", calls=0, micro_cny=0)
            self.assertEqual(d.decode(row)[0][1:], (no, yes))
        for change in [dict(reply="later"), dict(extra_ms=True), dict(calls=0), dict(micro_cny=-1),
                       dict(yes="travel", no="boundary"), dict(first="and"), dict(evidence="blocked")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                d.decode(dict(self.row, **change))
        self.observed["closed"] = False
        with self.assertRaises(ValueError):
            self.report()
        self.observed["closed"] = True
        self.rows.pop(self.key)
        with self.assertRaises(ValueError):
            self.report()

    def test_tiny_joint_cells_hidden(self):
        # Construct test-only UUIDs to exercise the release gate, never output an empirical result.
        codes = {key: "I" + uuid4().hex for key in self.rows}
        for sheet in self.frozen.values():
            sheet.update(source="HOLDOUT", reviewer="R" + uuid4().hex,
                         labels={codes[k]: v for k, v in sheet["labels"].items()})
        self.observed.update(sha256=d.digest(self.frozen), rows={codes[k]: v for k, v in self.rows.items()})
        self.assertEqual(self.report()["status"], "DESCRIPTIVE_UNVERIFIED")
        self.row["reply"] = "skip"
        self.assertEqual(self.report(), dict(status="SUPPRESSED", source="HOLDOUT", policy="SUGGEST_ONLY"))


if __name__ == "__main__":
    unittest.main()
