"""Only synthetic inputs. Run with python -B -m unittest discover -s lab -p test_pilot198.py."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

if __package__:
    from . import pilot198 as p
else:
    import pilot198 as p


class PilotTest(unittest.TestCase):
    def setUp(self):
        self.data = p.demo()

    def task(self):
        return p.analyze(self.data)["tasks"]["T1"]

    def test_primary_keeps_original_groups_and_separates_tasks(self):
        result = p.analyze(self.data)
        self.assertEqual(result["label"], p.SIM)
        self.assertEqual(p.self_check()["status"], "SELF_CHECK_OK")
        for t, direction in (("T1", 1), ("L1", -1)):
            entry = result["tasks"][t]
            self.assertAlmostEqual(entry["peer_minus_self"]["difference"], direction * .08)
            for arm in p.ARMS:
                group = entry["groups"][arm]
                self.assertEqual(group["pass_rate"]["denominator"], 125)
                self.assertEqual(group["details"]["completers"]["denominator"], 100)
                self.assertEqual(group["details"]["withdrawn"], 5)
                self.assertEqual(group["details"]["no_return"], p.fraction(10, 125))
                self.assertEqual(group["details"]["day"]["partial"], 10)
        self.assertEqual(result["tasks"]["T1"]["groups"]["peer"]["details"]["flags"]["declined"], 30)
        self.assertNotIn(self.data["people"][0]["id"], json.dumps(result))

    def test_time_boundaries_and_no_replacement_by_retries(self):
        row = self.data["people"][0]
        for seconds, expected in ((71999, "outside_window"), (72000, "pass"),
                                  (100799, "pass"), (100800, "outside_window")):
            row["delay_s"] = seconds
            self.assertEqual(p.validate(row, "SIMULATION", {})[1], expected)
        row["delay_s"] = 72000
        row["day"]["hint"] = 1
        self.assertEqual(p.validate(row, "SIMULATION", {})[1], "other_complete")
        row["day"].update(hint=0, retry=2, right=1)
        self.assertEqual(p.validate(row, "SIMULATION", {})[1], "other_complete")
        row["day"]["right"] = 2
        self.assertEqual(p.validate(row, "SIMULATION", {})[1], "pass")
        row["day"] = None
        with self.assertRaises(ValueError):
            p.analyze(self.data)

    def test_waits_zero_denominator_cost_and_shared_minutes(self):
        row = self.task()["groups"]
        self.assertIsNone(row["self"]["details"]["cost"]["minutes_per_completed_help"])
        self.assertEqual(row["self"]["details"]["median_wait_s"], 114.5)
        self.assertEqual(row["self"]["details"]["p95_wait_s"], 164)
        peer = row["peer"]["details"]
        self.assertEqual(peer["flags"]["no_response"], 10)
        self.assertEqual(peer["flags"]["timeout"], 10)
        self.assertEqual(peer["cost"], dict(sessions=30, teaching_minutes=450, preparation_minutes=60,
                                            total_coordination_minutes=50, minutes_per_completed_help=7.5))
        self.assertIsNone(p.fraction(0, 0)["rate"])
        self.assertIsNone(p.contrast((1, 5), (0, 0)))

    def test_inconsistent_shared_sessions_are_rejected(self):
        self.data["people"][120]["session"]["prep_s"] += 1
        with self.assertRaises(ValueError):
            p.analyze(self.data)
        self.data = p.demo()
        self.data["people"][360]["session"]["id"] = self.data["people"][120]["session"]["id"]
        with self.assertRaises(ValueError):
            p.analyze(self.data)

    def test_newcombe_symmetry_and_wilson_extremes(self):
        self.assertAlmostEqual(p.wilson(5, 10)[0], .236593090512564)
        self.assertAlmostEqual(p.wilson(0, 10)[0], 0)
        self.assertAlmostEqual(p.wilson(10, 10)[1], 1)
        x = p.contrast((10, 10), (0, 10))
        self.assertAlmostEqual(x["ci95"][0], 1 - 2**.5 * p.Z**2 / (10 + p.Z**2))
        self.assertAlmostEqual(x["ci95"][1], 1.)
        for a, b in (((7, 10), (3, 10)), ((9, 25), (53, 108))):
            left, right = p.contrast(a, b), p.contrast(b, a)
            self.assertAlmostEqual(left["ci95"][1], -right["ci95"][0])
            self.assertLessEqual(left["ci95"][0], left["difference"])
            self.assertGreaterEqual(left["ci95"][1], left["difference"])

    def test_small_task_or_complement_hides_both_arms_and_contrast(self):
        self.data["people"] = self.data["people"][:4] + self.data["people"][120:]
        self.data["groups"]["T1"]["self"] = dict(assigned=4, withdrawn=0)
        self.assertEqual(self.task(), p.HIDDEN)
        self.data = p.demo()
        self.data["people"] = self.data["people"][:64] + self.data["people"][120:]
        self.data["groups"]["T1"]["self"] = dict(assigned=64, withdrawn=0)
        self.assertEqual(self.task(), p.HIDDEN)  # 60 passes but only four others.
        self.data["people"] = self.data["people"][:60] + self.data["people"][64:]
        self.data["groups"]["T1"]["self"] = dict(assigned=60, withdrawn=0)
        self.assertEqual(self.task(), p.HIDDEN)  # A homogeneous result would expose every person's outcome.

    def test_suppress_joint_cells_and_review(self):
        self.data["people"][0]["extra_help"] = 1
        self.data["review"]["fp"] = 1
        report = p.analyze(self.data)
        self.assertEqual(report["review"], p.HIDDEN)
        for arm in p.ARMS:
            self.assertEqual(report["tasks"]["T1"]["groups"][arm]["details"], p.HIDDEN)

    def test_unknown_group_exits_disable_primary_and_cannot_be_back_solved(self):
        self.data["unlinked"] = 1
        one = p.analyze(self.data)
        self.assertEqual(one["status"], "RETAINED_ONLY")
        self.assertIsNone(one["tasks"]["T1"]["peer_minus_self"])
        self.assertEqual(one["unlinked"], p.HIDDEN)
        self.data["unlinked"] = 4
        self.assertEqual(p.analyze(self.data), one)
        self.data["unlinked"] = 10
        lo, hi = self.task()["unlinked_bounds"]
        for assigned_peer in range(11):
            self.assertLessEqual(lo, 70 / (125 + assigned_peer) - (70 - assigned_peer) / (135 - assigned_peer))
            self.assertGreaterEqual(hi, (70 + assigned_peer) / (125 + assigned_peer) - 60 / (135 - assigned_peer))
        self.data["unlinked"] = None
        self.assertEqual(self.task()["unlinked_bounds"], [-1, 1])

    def test_gate_and_safety_precedence(self):
        self.assertEqual(p.analyze(p.template())["status"], "NO_DATA")
        for gate in p.GATES:
            self.data["gates"][gate] = 0
            self.assertEqual(p.analyze(self.data)["status"], "NOT_READY")
            self.data["gates"][gate] = 1
        for risk in p.RISKS:
            self.data["incidents"][risk] = 1
            result = p.analyze(self.data)
            self.assertEqual(result["status"], "STOP")
            self.assertNotIn("tasks", result)
            self.data["incidents"][risk] = 0

    def test_reject_free_text_extra_fields_inconsistent_totals_and_relabelled_demo(self):
        for patch in (dict(name="合成标记"), dict(id="s001"), dict(pre=True), dict(task="other"),
                      dict(wait_s=-1), dict(timeout=.5), dict(arm="new"), dict(help="completed")):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                d = p.demo()
                d["people"][0].update(patch)
                p.analyze(d)
        self.data["groups"]["T1"]["peer"]["assigned"] += 1
        with self.assertRaises(ValueError):
            p.analyze(self.data)
        self.data = p.demo()
        self.data["source"] = "TRIAL"
        with self.assertRaises(ValueError):
            p.analyze(self.data)
        self.data = p.demo()
        self.data["people"][0]["id"] = self.data["people"][1]["id"]
        with self.assertRaises(ValueError):
            p.analyze(self.data)

    def test_cli_blank_template_duplicate_json_and_redacted_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "demo.json"

            def run(command):
                return subprocess.run([sys.executable, "-B", p.__file__, command, str(path)], capture_output=True,
                                      encoding="utf-8", timeout=15)

            self.assertEqual(run("template").returncode, 0)
            self.assertEqual(run("template").returncode, 1)
            self.assertEqual(json.loads(run("report").stdout)["status"], "NO_DATA")
            path.write_text('{"private-example": 1,"private-example": 1}', encoding="utf-8")
            with self.assertRaises(ValueError):
                p.load(path)
            failed = run("report")
            self.assertEqual(failed.returncode, 1)
            self.assertEqual(failed.stdout, "")
            self.assertNotIn("private-example", failed.stderr)
            self.data["incidents"]["over_capacity"] = 1
            path.write_text(json.dumps(self.data), encoding="utf-8")
            stopped = run("report")
            self.assertEqual(stopped.returncode, 2)
            self.assertEqual(json.loads(stopped.stdout)["status"], "STOP")


if __name__ == "__main__":
    unittest.main()
