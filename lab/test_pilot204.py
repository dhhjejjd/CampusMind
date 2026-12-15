"""Private two-stage workflow checks using only constructed SIMULATION rows."""

from collections import Counter
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import pilot204 as u
else:
    import pilot204 as u


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        inputs = u.templates()
        self.plan, self.pilot, self.roster = inputs["plan"], inputs["pretest"], inputs["roster"]
        self.plan.update(protocol=u.digest("SIMULATION only"), source="SIMULATION")
        for assumptions in self.plan["tasks"].values():
            assumptions.update(baseline_bp=3000, lift_bp=4000, retention_bp=10000)
        for records in [self.pilot, self.roster]:
            records.update(authorized=True, isolated=True, consented=True, closed=True)
        for i in range(20):
            runs = [dict(task=t, done=1, assisted=0, steps=3, seconds=60) for t in u.p.TASKS]
            self.pilot["people"].append(dict(id=f"D{i:032x}", runs=runs))
        for j, task in enumerate(u.p.TASKS):
            for i in range(58):
                self.roster["people"].append(dict(id=f"D{100+j*58+i:032x}", task=task, pre=i % 3))

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["pilot204.py", *map(str, args)]), redirect_stdout(out), redirect_stderr(err):
            result = u.main()
        self.assertNotIn("D0000000000", out.getvalue() + err.getvalue())
        return result, json.loads(out.getvalue()) if out.getvalue() else {}

    def write(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data), encoding="utf8")
        return path

    def draw(self):
        target = self.root / "draw"
        result = u.assign(self.plan, self.pilot, self.roster, target)
        self.assertEqual(result["status"], "ALLOCATED")
        return u.pinned(target, result["sha256"])

    def outcomes(self, draw):
        trial = u.p.template()
        trial.update(gates=dict.fromkeys(u.p.GATES, 1), unlinked=0)
        counts = Counter()
        prototype = u.p.demo()["people"][0]
        for seat in draw["seats"]:
            task, arm = seat["task"], seat["arm"]
            counts[task, arm] += 1
            row = dict(deepcopy(prototype), **seat)
            row["day"]["right"] = 2 if counts[task, arm] <= 12 else 1
            trial["people"].append(row)
            trial["groups"][task][arm]["assigned"] += 1
        return trial

    def test_default_gates_and_stop_precedence(self):
        self.assertEqual(self.cli(), (0, u.NO_DATA))
        self.assertEqual(u.pretest(self.plan, u.templates()["pretest"]), u.NO_DATA)
        self.pilot["consented"] = False
        self.assertEqual(u.pretest(self.plan, self.pilot), u.NO_DATA)
        self.pilot["incidents"]["disclosure"] = 1
        self.assertEqual(u.pretest(self.plan, self.pilot), u.STOP)
        self.assertEqual(u.assign(self.plan, self.pilot, self.roster, self.root / "unused"), u.STOP)
        self.assertFalse((self.root / "unused").exists())

    def test_design_multiplicity_and_attrition(self):
        self.assertEqual(u.power(self.plan)["total"], 116)
        for assumptions in self.plan["tasks"].values():
            assumptions.update(baseline_bp=5000, lift_bp=1000, retention_bp=8500)
        result = u.power(self.plan)
        self.assertEqual((result["total"], result["alpha_each"]), (2616, .025))
        self.assertEqual(result["tasks"]["T1"]["itt_self"], .425)
        self.plan["tasks"]["L1"]["design_bp"] = 12500
        self.assertGreater(u.power(self.plan)["tasks"]["L1"]["per_arm"], 654)
        for number in (True, 0, -1, 5000):
            self.plan["tasks"]["T1"]["lift_bp"] = number
            with self.assertRaises(ValueError):
                u.power(self.plan)

    def test_pretest_order_threshold_and_privacy(self):
        self.assertEqual(u.pretest(self.plan, self.pilot)["usability"], u.p.HIDDEN)
        mixed = deepcopy(self.pilot)
        for person in mixed["people"][:5]:
            for run in person["runs"]:
                run["assisted"] = 1
        self.assertEqual(u.pretest(self.plan, mixed)["usability"]["T1"]["independent"]["rate"], .75)
        for row in self.pilot["people"][:3]:
            row["runs"][1]["assisted"] = 1
        review = u.pretest(self.plan, self.pilot)
        self.assertEqual((review["status"], review["usability"]), ("PRETEST_READY", u.p.HIDDEN))
        self.pilot["people"][3]["runs"][1]["done"] = 0
        self.assertEqual(u.pretest(self.plan, self.pilot)["status"], "REVISE")
        self.pilot["people"][0]["runs"].reverse()
        with self.assertRaises(ValueError):
            u.pretest(self.plan, self.pilot)
        self.pilot["people"] = self.pilot["people"][10:]
        self.assertEqual(u.pretest(self.plan, self.pilot)["status"], "SIZE_REVIEW")

    def test_no_source_relabelling_overlap_or_identifiers(self):
        with self.assertRaises(ValueError):
            u.pretest(dict(self.plan, source="TRIAL"), self.pilot)
        self.roster["people"][0]["id"] = self.pilot["people"][3]["id"]
        with self.assertRaises(ValueError):
            self.draw()
        self.pilot["people"][0]["name"] = "forbidden"
        with self.assertRaises(ValueError):
            u.pretest(self.plan, self.pilot)

    def test_strata_and_closed_size(self):
        row = self.roster["people"].pop()
        self.assertEqual(u.assign(self.plan, self.pilot, self.roster, self.root / "draw")["status"], "SIZE_REVIEW")
        self.roster["people"].append(row)
        draw = self.draw()
        groups = Counter((r["task"], r["pre"], r["arm"]) for r in draw["seats"])
        for task in u.p.TASKS:
            for level in range(3):
                self.assertLessEqual(abs(groups[task, level, "self"] - groups[task, level, "peer"]), 1)
            self.assertEqual(sum(groups[task, i, "peer"] for i in range(3)), 29)
        with self.assertRaises(FileExistsError):
            self.draw()

    def test_no_switching_or_forged_withdrawal(self):
        draw = self.draw()
        trial = self.outcomes(draw)
        answer = trial["people"].pop()
        cell = trial["groups"][answer["task"]][answer["arm"]]
        cell["withdrawn"] = 1
        report = u.report(self.plan, draw, trial)
        self.assertEqual(report["tasks"][answer["task"]]["groups"][answer["arm"]]["pass_rate"]["denominator"], 29)
        cell.update(assigned=28, withdrawn=0)
        with self.assertRaises(ValueError):
            u.report(self.plan, draw, trial)
        trial["unlinked"] = 1
        report = u.report(self.plan, draw, trial)
        self.assertEqual(report["status"], "RETAINED_ONLY")
        self.assertIsNone(report["tasks"]["L1"]["peer_minus_self"])
        trial["people"][0]["pre"] = (trial["people"][0]["pre"] + 1) % 3
        with self.assertRaises(ValueError):
            u.report(self.plan, draw, trial)
        trial["incidents"]["over_capacity"] = 1
        self.assertEqual(u.report(self.plan, draw, trial), u.STOP)

    def test_all_commands_and_external_pins(self):
        plan = self.write("plan", self.plan)
        pilot = self.write("pilot", self.pilot)
        roster = self.write("roster", self.roster)
        fixed, draw = self.root / "sealed", self.root / "private"
        self.assertEqual(self.cli("power", plan)[1]["status"], "PLANNING_ONLY")
        pin = self.cli("freeze", plan, fixed)[1]["sha256"]
        self.assertEqual(self.cli("freeze", plan, fixed)[0], 1)
        pp = self.cli("pretest", fixed, pilot, "--pin", pin)[1]["sha256"]
        self.assertEqual(self.cli("assign", fixed, pilot, roster, draw, "--pin", pin, "--pilot-pin", "bad")[0], 1)
        dp = self.cli("assign", fixed, pilot, roster, draw, "--pin", pin, "--pilot-pin", pp)[1]["sha256"]
        trial = self.outcomes(u.p.load(draw))
        observed = self.write("observed", trial)
        args = ("report", fixed, draw, observed, "--pin", pin, "--draw-pin", dp, "--trial-pin", u.digest(trial))
        code, summary = self.cli(*args)
        self.assertEqual((code, summary["label"]), (0, u.p.SIM))
        self.assertEqual(summary["tasks"]["L1"]["groups"]["peer"]["pass_rate"]["numerator"], 12)
        trial["people"][0]["day"]["right"] = 0
        self.write("observed", trial)
        self.assertEqual(self.cli(*args)[0], 1)


if __name__ == "__main__":
    unittest.main()
