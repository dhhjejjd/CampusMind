"""Synthetic service records only. No institution data, claims or identifiers."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import economics205 as e
else:
    import economics205 as e


class TermLedger(unittest.TestCase):
    def setUp(self):
        self.data = e.template()
        self.data.update(source="SIMULATION", term="2026-autumn", scope="D" + e.digest("test scope"),
                         ledger="D" + e.digest("test ledger"), gates=dict.fromkeys(e.GATES, True))
        self.trial = self.data["trial"]
        self.trial.update(valid=40, model_calls=31, cells=[
            dict(result="completed", followup="returned", access="independent", n=20),
            dict(result="interrupted", followup="no_response", access="assisted", n=5),
            dict(result="declined", followup="not_invited", access="incomplete", n=5),
            dict(result="unserved", followup="not_invited", access="not_tested", n=10)])
        for role, minutes, yuan in zip(e.WORK, [120, 40, 60, 90], [80, 20, 30, 15]):
            self.trial["work"][role].update(minutes=minutes, allocated_micro_cny=yuan * 1000000)
        self.trial["expenses"].update(equipment=45000000, model=9999999, other=1)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["economics205.py", *map(str, args)]), redirect_stdout(out), redirect_stderr(err):
            code = e.main()
        self.assertNotIn("sensitive", out.getvalue() + err.getvalue())
        return code, json.loads(out.getvalue()) if out.getvalue() else None

    def test_no_data_and_incident_priority(self):
        self.assertEqual(self.cli(), (0, e.NO_DATA))
        self.assertEqual(e.analyze(self.cli("template")[1]), e.NO_DATA)
        for key in e.GATES:
            self.assertEqual(e.analyze(dict(self.data, gates={**self.data["gates"], key: False})), e.NO_DATA)
        self.assertEqual(e.analyze(dict(self.data, trial=e.period())), e.NO_DATA)
        self.data["gates"]["closed"] = False
        self.data["incidents"]["duplicate_charge"] = 1
        self.assertEqual(e.analyze(self.data)["status"], "STOP")

    def test_units_denominators_and_no_invented_comparison(self):
        report = e.analyze(self.data)
        self.assertEqual(report["status"], "SIMULATION")
        self.assertEqual(report["feedback"]["intent"], "NOT_RECORDED")
        self.assertIsNone(report["trial_minus_reference"])
        row = report["trial"]
        self.assertEqual(row["total_micro_cny"], 200000000)
        self.assertEqual(row["excluding_volunteer_micro_cny"], 185000000)
        self.assertEqual((row["cny_per_completed"], row["cny_per_100"]), (10, 500))
        self.assertEqual(row["minutes_per_100"]["organizing"], 100)
        self.assertEqual(row["completion"]["rate"], .5)
        self.assertEqual(row["followup"]["rate"], .8)
        self.assertEqual(row["accessible_independent"]["rate"], .666667)

    def test_zero_and_unknown_are_distinct(self):
        self.trial["cells"] = [dict(result="unserved", followup="not_invited", access="not_tested", n=40)]
        row = e.analyze(self.data)["trial"]
        self.assertIsNone(row["cny_per_completed"])
        self.assertIsNone(row["accessible_independent"]["rate"])
        self.assertIsNone(row["followup"]["rate"])
        self.trial["expenses"]["model"] = None
        row = e.analyze(self.data)["trial"]
        self.assertIsNone(row["total_micro_cny"])
        self.assertIsNone(row["cny_per_100"])
        self.assertEqual(row["missing_costs"], ["model"])
        self.trial["expenses"]["model"] = 0
        self.trial["model_calls"] = 0
        self.trial["work"]["volunteer"]["allocated_micro_cny"] = None
        self.assertEqual(e.analyze(self.data)["trial"]["excluding_volunteer_micro_cny"], 175000001)

    def test_normalize_different_sizes_and_suppress_both(self):
        old = deepcopy(self.trial)
        old["cells"][0]["n"] = 60
        old["valid"] = 80
        self.data["reference"] = dict(comparable=True, period=old)
        delta = e.analyze(self.data)["trial_minus_reference"]
        self.assertEqual(delta["completed_per_100"], -25)
        self.assertEqual(delta["minutes_per_100"]["support"], 75)
        self.assertEqual(delta["cny_per_100"], 250)
        old["cells"][1]["n"] -= 1
        old["valid"] -= 1
        self.assertEqual(e.analyze(self.data), dict(status="SUPPRESSED", source="SIMULATION"))
        self.data["reference"]["comparable"] = False
        with self.assertRaises(ValueError):
            e.analyze(self.data)

    def test_intent_requires_distinct_authorized_evidence(self):
        self.data["feedback"] = dict(authorized=True, evidence="D" + e.digest("test review"),
                                     intent="conditional", reasons=["privacy", "effort"])
        report = e.analyze(self.data)
        self.assertEqual(report["feedback"], dict(intent="conditional", reasons=["effort", "privacy"]))
        for key in ("scope", "ledger", "feedback"):
            value = self.data[key] if key != "feedback" else self.data[key]["evidence"]
            self.assertNotIn(value, json.dumps(report))
        for patch_row in (dict(authorized=False), dict(evidence=self.data["ledger"]), dict(intent="contract"),
                          dict(reasons=["price quote"]), dict(reasons=["budget", "budget"]), dict(note="sensitive")):
            with self.assertRaises(ValueError):
                e.analyze(dict(self.data, feedback={**self.data["feedback"], **patch_row}))

    def test_reject_invalid_counts_and_relabelling(self):
        for update in (dict(source="INSTITUTION"), dict(term="sensitive"), dict(ledger=self.data["scope"]),
                       dict(contacts="sensitive")):
            with self.assertRaises(ValueError):
                e.analyze(dict(self.data, **update))
        for update in (dict(valid=41), dict(model_calls=0), dict(model_calls=True),
                       dict(valid=80, cells=self.trial["cells"] * 2),
                       dict(expenses={**self.trial["expenses"], "model": -1})):
            with self.assertRaises(ValueError):
                e.analyze(dict(self.data, trial={**self.trial, **update}))

    def test_cli_commitment_and_redaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "sensitive.json")
            path.write_text(json.dumps(self.data), encoding="utf8")
            pin = self.cli("digest", path)[1]["sha256"]
            code, report = self.cli("report", path, "--pin", pin)
            self.assertEqual((code, report), (0, e.analyze(self.data)))
            self.trial["model_calls"] += 1
            path.write_text(json.dumps(self.data), encoding="utf8")
            self.assertEqual(self.cli("report", path, "--pin", pin), (1, None))
            self.data["incidents"]["disclosure"] = 1
            path.write_text(json.dumps(self.data), encoding="utf8")
            self.assertEqual(self.cli("digest", path)[0], 2)
            path.write_text('{"sensitive":1,"sensitive":2}', encoding="utf8")
            self.assertEqual(self.cli("digest", path), (1, None))


if __name__ == "__main__":
    unittest.main()
