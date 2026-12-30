"""Aggregate one explicitly selected private trial CSV. No input means pending."""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import re
from statistics import mean, median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEFAULT_TEMPLATE = HERE / "participants.template.csv"
DEFAULT_OUT = HERE / "trial-summary-receipt.json"
MIN_PARTICIPANTS = 10
TASK_LIMIT_SEC = 75

EXPECTED_COLUMNS = [
    "participant_id", "role",
    "task1_sec", "task1_ok", "task2_sec", "task2_ok",
    "task3_sec", "task3_ok", "task4_sec", "task4_ok",
    "baseline_sec",
    "sus_q1", "sus_q2", "sus_q3", "sus_q4", "sus_q5",
    "sus_q6", "sus_q7", "sus_q8", "sus_q9", "sus_q10",
    "notes",
]
ALLOWED_ROLES = {"student", "teacher", "club", "staff"}
ANON_ID_RE = re.compile(r"P(?:0[1-9]|[1-9][0-9]{1,2})")


class TrialError(ValueError):
    """Only fixed field names and row positions belong in public diagnostics."""


def _protected_csv(source: Path) -> Path | None:
    if source.is_symlink():
        raise TrialError("Input links are not allowed")
    try:
        path = source.resolve(strict=True)
    except FileNotFoundError:
        return None
    if not path.is_file() or path.suffix.lower() != ".csv" or path.stat().st_nlink != 1:
        raise TrialError("Expected a regular CSV without links")
    if path == DEFAULT_TEMPLATE:
        # The public template can never supply observations, even if edited.
        header = ",".join(EXPECTED_COLUMNS)
        if path.stat().st_size > len(header) + 5 or path.read_text("utf-8-sig") not in (header, header + "\n"):
            raise TrialError("Public template must contain only the header")
        return None
    if path.is_relative_to(ROOT) or Path(os.path.abspath(source)).is_relative_to(ROOT):
        if not path.is_relative_to(ROOT / ".private"):
            raise TrialError("Repository input must be under .private/")
        # Without --no-index, tracked paths fail even when matched by .gitignore.
        ignored = subprocess.run(
            ["git", "--no-optional-locks", "check-ignore", "--quiet", "--",
             path.relative_to(ROOT).as_posix()],
            cwd=ROOT, capture_output=True, check=False,
        )
        if ignored.returncode != 0:
            raise TrialError("Repository input must be ignored and untracked")
    return path


def _parse_bool(raw: str, field: str) -> bool:
    if raw in {"1", "true"}:
        return True
    if raw in {"0", "false"}:
        return False
    raise TrialError(f"Invalid boolean flag for {field}")


def _parse_positive_sec(raw: str, field: str, tasks: int = 1) -> float:
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,2})(?:\.[0-9]{1,2})?", raw):
        raise TrialError(f"Invalid duration for {field}")
    value = float(raw)
    if not (0.5 * tasks <= value <= TASK_LIMIT_SEC * tasks):
        raise TrialError(f"Duration out of bounds for {field}")
    return value


def _parse_sus_item(raw: str, field: str) -> int:
    if raw not in ("1", "2", "3", "4", "5"):
        raise TrialError(f"SUS item {field} must be an integer in 1..5")
    return int(raw)


def compute_sus_score(answers: list[int]) -> float:
    if len(answers) != 10:
        raise TrialError("SUS requires exactly 10 item scores")
    total = 0
    for index, score in enumerate(answers, start=1):
        if type(score) is not int or not (1 <= score <= 5):
            raise TrialError(f"SUS item {index} out of 1..5 range")
        total += (score - 1) if (index % 2 == 1) else (5 - score)
    return round(total * 2.5, 4)


def pending_receipt() -> dict:
    return {"status": "pending_external", "humanParticipants": 0, "metrics": None}


def _parse_record(row: dict, seen_ids: set[str]) -> dict:
    pid = row["participant_id"]
    if not ANON_ID_RE.fullmatch(pid) or pid in seen_ids:
        raise TrialError("Invalid or duplicate participant_id")
    if row["role"] not in ALLOWED_ROLES:
        raise TrialError("Unsupported role")
    if row["notes"]:
        raise TrialError("The notes column must stay empty")
    seen_ids.add(pid)
    oks = [_parse_bool(row[f"task{i}_ok"], f"task{i}_ok") for i in range(1, 5)]
    times = [_parse_positive_sec(row[f"task{i}_sec"], f"task{i}_sec") for i in range(1, 5)]
    charged = [duration if ok else TASK_LIMIT_SEC for duration, ok in zip(times, oks)]
    answers = [_parse_sus_item(row[f"sus_q{i}"], f"sus_q{i}") for i in range(1, 11)]
    return {
        "role": row["role"],
        "taskSecs": charged,
        "totalTaskSec": sum(charged),
        "taskOks": oks,
        "baselineSec": _parse_positive_sec(row["baseline_sec"], "baseline_sec", 4),
        "sus": compute_sus_score(answers),
    }


def summarize_csv(csv_path: Path | None = None) -> dict:
    source = _protected_csv(csv_path) if csv_path is not None else None
    if source is None:
        return pending_receipt()
    seen_ids: set[str] = set()
    records = []
    with source.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != EXPECTED_COLUMNS:
            raise TrialError("Invalid CSV header")
        for row_no, fields in enumerate(reader, start=2):
            if len(fields) != len(EXPECTED_COLUMNS):
                raise TrialError(f"Row {row_no}: invalid field count")
            try:
                records.append(_parse_record(dict(zip(EXPECTED_COLUMNS, fields)), seen_ids))
            except TrialError as exc:
                raise TrialError(f"Row {row_no}: {exc}") from None
    if len(records) < MIN_PARTICIPANTS:
        return pending_receipt()

    n = len(records)
    sus_scores = [r["sus"] for r in records]
    totals = [r["totalTaskSec"] for r in records]
    baselines = [r["baselineSec"] for r in records]
    paired_reductions = [(r["baselineSec"] - r["totalTaskSec"]) / r["baselineSec"] for r in records]
    med_total = median(totals)
    med_base = median(baselines)
    role_counts: dict[str, int] = {}
    for r in records:
        role_counts[r["role"]] = role_counts.get(r["role"], 0) + 1

    per_task_tcr = {
        f"task{i + 1}": round(sum(1 for r in records if r["taskOks"][i]) / n, 4)
        for i in range(4)
    }
    per_task_median = {
        f"task{i + 1}": round(median(r["taskSecs"][i] for r in records), 2)
        for i in range(4)
    }
    total_attempts = n * 4
    total_successes = sum(sum(1 for ok in r["taskOks"] if ok) for r in records)

    return {
        "schemaVersion": 1,
        "kind": "human-usability-sus-trial",
        "protocol": "competition/human_trial/TRIAL_PROTOCOL.md",
        "minimumRequiredParticipants": MIN_PARTICIPANTS,
        "status": "measured",
        "humanParticipants": n,
        "roleBreakdown": dict(sorted(role_counts.items())),
        "metrics": {
            "sus": {
                "mean": round(mean(sus_scores), 2),
                "median": round(median(sus_scores), 2),
                "min": round(min(sus_scores), 2),
                "max": round(max(sus_scores), 2),
            },
            "taskCompletionRate": {
                "overall": round(total_successes / total_attempts, 4),
                "completedTasks": total_successes,
                "totalTasks": total_attempts,
                "byTask": per_task_tcr,
            },
            "timingSec": {
                "fourTaskTotalMedian": round(med_total, 2),
                "traditionalBaselineMedian": round(med_base, 2),
                "medianReductionRatio": round((med_base - med_total) / med_base, 4),
                "pairedIndividualReductionMedian": round(median(paired_reductions), 4),
                "byTaskMedian": per_task_median,
            },
        },
    }


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. Use --help for the supported options.\n")


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--csv", type=Path, help="explicitly selected private participant CSV")
    parser.add_argument("--out", type=Path, help="optional new JSON receipt, never overwritten")
    args = parser.parse_args(argv)
    try:
        if args.out is not None:
            if args.out.suffix.lower() != ".json" or (
                args.csv is not None and args.csv.resolve() == args.out.resolve()
            ):
                raise TrialError("Output must be a separate new JSON file")
        encoded = json.dumps(summarize_csv(args.csv), indent=2, allow_nan=False) + "\n"
        if args.out is not None:
            with args.out.open("x", encoding="utf-8", newline="\n") as output:
                output.write(encoded)
        sys.stdout.write(encoded)
        return 0
    except TrialError as error:
        print(f"Trial: {error}", file=sys.stderr)
    except (OSError, RuntimeError, csv.Error, ValueError):
        print("Trial: cannot read CSV or create a new JSON receipt", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
