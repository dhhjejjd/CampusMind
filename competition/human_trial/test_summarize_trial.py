"""Synthetic, isolated contract fixtures only. No human results are published."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from competition.human_trial import summarize_trial as trial


HEADER = ",".join(trial.EXPECTED_COLUMNS)
PENDING = {"status": "pending_external", "humanParticipants": 0, "metrics": None}


def _row(pid: str, role: str = "student", secs=(35, 22, 28, 40), oks=(1, 1, 1, 1),
         baseline: float = 250, sus=(5, 1, 5, 1, 5, 1, 5, 1, 5, 1), notes: str = "") -> str:
    return ",".join(map(str, [
        pid, role,
        secs[0], oks[0], secs[1], oks[1], secs[2], oks[2], secs[3], oks[3],
        baseline, *sus, notes,
    ]))


class SummarizeTrialTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / "synthetic-only.csv"

    def _write(self, *lines, header=HEADER):
        self.path.write_text("\n".join([header, *lines]) + "\n", encoding="utf-8-sig")

    def _cli(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = trial.main(list(map(str, args)))
        return code, out.getvalue(), err.getvalue()

    def test_missing_or_template_or_under_ten_stays_pending_external(self):
        self.assertEqual(HEADER, trial.DEFAULT_TEMPLATE.read_text("utf-8").rstrip("\n"))
        self.assertEqual(PENDING, json.loads(trial.DEFAULT_OUT.read_text("utf-8")))
        for source in (None, self.path, trial.DEFAULT_TEMPLATE):
            self.assertEqual(PENDING, trial.summarize_csv(source))
        for n in (0, 1, 9):
            self._write(*[_row(f"P{i:02d}") for i in range(1, n + 1)])
            self.assertEqual(PENDING, trial.summarize_csv(self.path))
        with patch.object(trial, "_protected_csv", side_effect=AssertionError("unexpected lookup")):
            code, out, err = self._cli()
        self.assertEqual((0, PENDING, ""), (code, json.loads(out), err))

    def test_ten_uses_all_attempts_and_paired_penalized_times(self):
        # Three paired cohorts have (charged time, baseline) (40,80), (105,105),
        # (120,60). Median paired reduction is 0. Median totals give -0.3125.
        a = [_row(f"P{i:02d}", secs=(10,) * 4, baseline=80) for i in range(1, 5)]
        b = [_row(f"P{i:02d}", secs=(10, 10, 10, 1), oks=(1, 1, 1, 0), baseline=105)
             for i in range(5, 8)]
        c = [_row(f"P{i:02d}", secs=(15, 15, 15, 75), baseline=60) for i in range(8, 11)]
        self._write(*a, *b, *c)
        result = trial.summarize_csv(self.path)
        self.assertEqual("measured", result["status"])
        self.assertEqual(10, result["humanParticipants"])
        tcr = result["metrics"]["taskCompletionRate"]
        self.assertEqual((37, 40, 0.925), (tcr["completedTasks"], tcr["totalTasks"], tcr["overall"]))
        self.assertEqual(0.7, tcr["byTask"]["task4"])
        timing = result["metrics"]["timingSec"]
        self.assertEqual(75, timing["byTaskMedian"]["task4"])
        self.assertEqual(105, timing["fourTaskTotalMedian"])
        self.assertEqual(80, timing["traditionalBaselineMedian"])
        self.assertEqual(0, timing["pairedIndividualReductionMedian"])
        self.assertEqual(-0.3125, timing["medianReductionRatio"])
        self._write(*reversed(a + b + c))
        self.assertEqual(result, trial.summarize_csv(self.path))

    def test_fifteen_valid_participants_compute_exact_sus_and_medians(self):
        # Verify SUS boundary points directly: all best -> 100.0, all neutral 3 -> 50.0, all worst -> 0.0
        self.assertEqual(100.0, trial.compute_sus_score([5, 1, 5, 1, 5, 1, 5, 1, 5, 1]))
        self.assertEqual(50.0, trial.compute_sus_score([3, 3, 3, 3, 3, 3, 3, 3, 3, 3]))
        self.assertEqual(0.0, trial.compute_sus_score([1, 5, 1, 5, 1, 5, 1, 5, 1, 5]))

        with tempfile.TemporaryDirectory() as tmp:
            csv_file = Path(tmp) / "fifteen.csv"
            rows = [HEADER]
            # Group A (7 students): sus=(5,1,5,1,5,1,5,1,5,1) -> 100.0, total=120s, baseline=240s, all ok
            # Group B (5 students): sus=(4,2,4,2,4,2,4,2,4,2) -> 75.0,  total=150s, baseline=300s, all ok
            # Group C (3 teachers): SUS 50, charged total 195s, baseline 300s, task4_ok=0.
            for i in range(1, 8):
                rows.append(_row(f"P{i:02d}", "student", (30, 20, 30, 40), (1, 1, 1, 1), 240,
                                 (5, 1, 5, 1, 5, 1, 5, 1, 5, 1)))
            for i in range(8, 13):
                rows.append(_row(f"P{i:02d}", "student", (35, 25, 40, 50), (1, 1, 1, 1), 300,
                                 (4, 2, 4, 2, 4, 2, 4, 2, 4, 2)))
            for i in range(13, 16):
                rows.append(_row(f"P{i:02d}", "teacher", (40, 30, 50, 60), (1, 1, 1, 0), 300,
                                 (3, 3, 3, 3, 3, 3, 3, 3, 3, 3)))
            csv_file.write_text("\n".join(rows) + "\n", encoding="utf-8")

            res = trial.summarize_csv(csv_file)
            self.assertEqual("measured", res["status"])
            self.assertEqual(15, res["humanParticipants"])
            self.assertEqual({"student": 12, "teacher": 3}, res["roleBreakdown"])

            sus = res["metrics"]["sus"]
            # Mean = (7*100 + 5*75 + 3*50) / 15 = 1225 / 15 = 81.67; Median (8th sorted) = 75.0
            self.assertEqual(81.67, sus["mean"])
            self.assertEqual(75.0, sus["median"])
            self.assertEqual(50.0, sus["min"])
            self.assertEqual(100.0, sus["max"])

            tcr = res["metrics"]["taskCompletionRate"]
            self.assertEqual(57, tcr["completedTasks"])
            self.assertEqual(60, tcr["totalTasks"])
            self.assertEqual(0.95, tcr["overall"])
            self.assertEqual(0.8, tcr["byTask"]["task4"])

            timing = res["metrics"]["timingSec"]
            self.assertEqual(150.0, timing["fourTaskTotalMedian"])
            self.assertEqual(300.0, timing["traditionalBaselineMedian"])
            self.assertEqual(0.5, timing["medianReductionRatio"])

    def test_out_of_range_sus_or_pii_or_duplicate_id_raises(self):
        bad_cases = [
            ("sus_zero", [_row("P01", sus=(0, 2, 3, 4, 5, 1, 2, 3, 4, 5))]),
            ("sus_six", [_row("P01", sus=(6, 2, 3, 4, 5, 1, 2, 3, 4, 5))]),
            ("sus_negative", [_row("P01", sus=(-1, 2, 3, 4, 5, 1, 2, 3, 4, 5))]),
            ("sus_float", [_row("P01", sus=("3.5", 2, 3, 4, 5, 1, 2, 3, 4, 5))]),
            ("real_student_id", [_row("20230101")]),
            ("duplicate_id", [_row("P01"), _row("P01")]),
            ("free_text", [_row("P01", notes="synthetic-only")]),
            ("zero_id", [_row("P00")]),
            ("zero_alias", [_row("P000")]),
            ("padded_alias", [_row("P01"), _row("P001")]),
            ("short_alias", [_row("P01"), _row("P1")]),
            ("whitespace_alias", [_row("P01"), _row("P01 ")]),
            ("lowercase_alias", [_row("P01"), _row("p01")]),
            ("unicode_alias", [_row("P01"), _row("P０１")]),
            ("wrong_role", [_row("P01", role="other")]),
            ("bad_flag", [_row("P01", oks=(1, 1, 1, 2))]),
            ("extra_column", [_row("P01") + ","]),
            ("extra_payload", [_row("P01") + ",synthetic-only"]),
            ("missing_trailing_column", [_row("P01").rstrip(",")]),
            ("invalid_quoted_record", ['"' + _row("P01")]),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for label, body in bad_cases:
                with self.subTest(case=label):
                    path = Path(tmp) / f"{label}.csv"
                    path.write_text("\n".join([HEADER, *body]) + "\n", encoding="utf-8")
                    code, output, _ = self._cli("--csv", path)
                    self.assertEqual((2, ""), (code, output))

    def test_header_validation_and_nonfinite_or_out_of_range_values(self):
        for header in (HEADER + ",extra", HEADER[:-6], HEADER.replace("role", "notes"),
                       HEADER.replace("task1_sec,task1_ok", "task1_ok,task1_sec")):
            self._write(_row("P01"), header=header)
            with self.assertRaises(ValueError):
                trial.summarize_csv(self.path)
        for bad in ("NaN", "inf", "-Infinity", "1e999", "-1", "0", "0.49", "1.005", "301", ""):
            for index in (2, 4, 6, 8, 10):
                fields = _row("P01").split(",")
                fields[index] = bad
                self._write(",".join(fields))
                with self.subTest(column=index, duration=bad), self.assertRaises(ValueError):
                    trial.summarize_csv(self.path)
        for bad_row in (_row("P01", secs=(10, 10, 10, 75.01)), _row("P01", baseline=1.99)):
            self._write(bad_row)
            with self.assertRaises(ValueError):
                trial.summarize_csv(self.path)

    def test_every_sus_item_is_checked_even_after_ten_good_rows(self):
        good = [_row(f"P{i:02d}") for i in range(1, 11)]
        for i in range(10):
            answers = [3] * 10
            answers[i] = 6
            self._write(*good, _row("P11", sus=answers))
            with self.subTest(question=i + 1), self.assertRaisesRegex(ValueError, "SUS"):
                trial.summarize_csv(self.path)
        for answers in ([3] * 9, [3] * 11, [3] * 9 + [True], [3] * 9 + [3.0]):
            with self.assertRaises(ValueError):
                trial.compute_sus_score(answers)
        self._write(*good, _row("P10"))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            trial.summarize_csv(self.path)

    def test_all_failed_attempts_use_cap_and_keep_negative_reduction(self):
        self._write(*[_row(f"P{i:02d}", secs=(0.5, 1, 2, 3), oks=(0, 0, 0, 0),
                          baseline=150, sus=(1, 5) * 5) for i in range(1, 11)])
        metrics = trial.summarize_csv(self.path)["metrics"]
        self.assertEqual(0, metrics["sus"]["mean"])
        self.assertEqual(0, metrics["taskCompletionRate"]["overall"])
        self.assertEqual(40, metrics["taskCompletionRate"]["totalTasks"])
        self.assertEqual(300, metrics["timingSec"]["fourTaskTotalMedian"])
        self.assertEqual(-1, metrics["timingSec"]["pairedIndividualReductionMedian"])

    def test_no_private_input_in_output_or_diagnostics(self):
        marker = "NEVER_ECHO"
        self.path = self.folder / (marker + ".csv")
        out_path = self.folder / "receipt.json"
        for index in range(len(trial.EXPECTED_COLUMNS)):
            fields = _row("P01").split(",")
            fields[index] = marker
            self._write(",".join(fields))
            code, out, err = self._cli("--csv", self.path, "--out", out_path)
            self.assertEqual((2, ""), (code, out))
            self.assertNotIn(marker, err)
            self.assertNotIn("Traceback", err)
            self.assertFalse(out_path.exists())
        for invalid in (b"\xffNEVER_ECHO", (HEADER + ",NEVER_ECHO").encode()):
            self.path.write_bytes(invalid)
            code, out, err = self._cli("--csv", self.path)
            self.assertEqual((2, ""), (code, out))
            self.assertNotIn(marker, err)
        self._write(*[_row(f"P{i:02d}") for i in range(1, 11)])
        code, out, err = self._cli("--csv", self.path, "--out", out_path)
        self.assertEqual((0, ""), (code, err))
        self.assertEqual(out, out_path.read_text("utf-8"))
        for forbidden in (marker, "P01", "P10", "participant_id", "sus_q", "notes", "sourceCsv"):
            self.assertNotIn(forbidden, out)

    def test_never_overwrites_input_or_existing_output(self):
        self._write(_row("P01"))
        original = self.path.read_bytes()
        previous = self.folder / "previous.json"
        previous.write_bytes(b"previous")
        for target in (self.path, previous, self.folder / "invalid.csv"):
            code, out, _ = self._cli("--csv", self.path, "--out", target)
            self.assertEqual((2, ""), (code, out))
            self.assertEqual(original, self.path.read_bytes())
            self.assertEqual(b"previous", previous.read_bytes())
        missing = self.folder / "missing.json"
        self.assertEqual(2, self._cli("--csv", missing, "--out", missing)[0])
        self.assertFalse(missing.exists())

    def test_linked_input_or_output_cannot_alias_another_file(self):
        self._write(_row("P01"))
        original = self.path.read_bytes()
        hard_link = self.folder / "alias.json"
        try:
            hard_link.hardlink_to(self.path)
        except OSError:
            self.skipTest("hard links unavailable in the temporary directory")
        with self.assertRaises(ValueError):
            trial.summarize_csv(self.path)
        self.assertEqual(2, self._cli("--csv", self.path, "--out", hard_link)[0])
        self.assertEqual(original, hard_link.read_bytes())
        self.assertEqual(original, self.path.read_bytes())

    def test_repository_requires_ignored_untracked_private_file_and_empty_template(self):
        self._write(_row("P01"))
        with patch.object(trial, "ROOT", self.folder):
            with self.assertRaises(ValueError):
                trial.summarize_csv(self.path)
            with patch.object(trial, "DEFAULT_TEMPLATE", self.path), self.assertRaises(ValueError):
                trial.summarize_csv(self.path)
            private = self.folder / ".private" / "synthetic.csv"
            private.parent.mkdir()
            private.write_bytes(self.path.read_bytes())
            with patch.object(trial.subprocess, "run") as run:
                for result in (1, 128):
                    run.return_value.returncode = result
                    with self.assertRaises(ValueError):
                        trial.summarize_csv(private)
                run.return_value.returncode = 0
                self.assertEqual(PENDING, trial.summarize_csv(private))
                self.assertNotIn("--no-index", run.call_args.args[0])
                self.assertIn("check-ignore", run.call_args.args[0])
                self.assertTrue(run.call_args.kwargs["capture_output"])


if __name__ == "__main__":
    unittest.main()
