"""Offline verification and paired statistics for the frozen benchmark-v2 receipt."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys

from build_graph_index import HERE, build
from freeze import digest
from run_benchmark_v2 import jobs, prepare
from scoring import judge, latency, mcnemar
from verify_frozen_baseline import archived_manifest, check_archived_inputs

sys.path.insert(0, str(HERE.parent))
import deepseek_api as api

DEFAULT_RECEIPT = HERE / "runs" / "deepseek-benchmark-v2.json"
HEADER_KEYS = {
    "startedAt", "completedAt", "freeze", "model", "endpoint", "prices",
    "protocol", "candidateCount", "rows",
}
ROW_KEYS = {
    "sequence", "id", "arm", "retrievalUs", "selected", "chains", "status", "model",
    "ms", "raw", "responseSha", "promptSha", "promptTokens", "outputTokens",
    "cacheHit", "cacheMiss",
}


class VerificationError(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise VerificationError(reason)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise VerificationError("duplicate JSON key: " + key)
        result[key] = value
    return result


def load_receipt(path):
    encoded = path.read_bytes()
    try:
        value = json.loads(encoded, object_pairs_hook=_unique_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise VerificationError("receipt is not valid JSON") from error
    return value, encoded


def _timestamp(value, field):
    require(isinstance(value, str), field + " is not a string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise VerificationError(field + " is not an ISO timestamp") from error
    require(parsed.tzinfo is not None, field + " lacks a timezone")
    return parsed


def _validate_header(receipt, frozen, index):
    require(isinstance(receipt, dict), "receipt must be a JSON object")
    require(set(receipt) == HEADER_KEYS, "unexpected receipt header fields")
    require(receipt["protocol"] == frozen["protocol"], "protocol mismatch")
    require(receipt["endpoint"] == api.URL, "endpoint mismatch")
    require(receipt["model"] == api.MODEL, "model mismatch")
    require(receipt["prices"] == api.TARIFF, "tariff mismatch")
    require(receipt["freeze"] == digest(HERE / "freeze.json"), "freeze digest mismatch")
    require(type(receipt["candidateCount"]) is int
            and receipt["candidateCount"] == len(index.clauses) == frozen["clauses"],
            "candidate count mismatch")
    started = _timestamp(receipt["startedAt"], "startedAt")
    completed = _timestamp(receipt["completedAt"], "completedAt")
    require(completed >= started, "receipt completes before it starts")
    require(isinstance(receipt["rows"], list) and len(receipt["rows"]) == 240,
            "receipt must contain exactly 240 rows")


def _summary(rows, judgments, arm):
    arm_rows = [row for row in rows if row["arm"] == arm]
    counts = Counter(judgments[(row["id"], arm)] for row in arm_rows)
    correct = counts["correct"]
    return {
        "correct": correct,
        "total": len(arm_rows),
        "accuracy": round(correct / len(arm_rows), 6),
        "outcomes": dict(sorted(counts.items())),
        "latency": latency(arm_rows),
        "tokens": {
            "prompt": sum(row["promptTokens"] for row in arm_rows),
            "output": sum(row["outputTokens"] for row in arm_rows),
            "cacheHit": sum(row["cacheHit"] for row in arm_rows),
            "cacheMiss": sum(row["cacheMiss"] for row in arm_rows),
        },
        "estimatedCny": round(api.estimate(arm_rows), 6),
    }


def verify(receipt, *, encoded=None, index=None, frozen=None, actual=None):
    """Verify all receipt bytes and return a deterministic offline report."""
    if frozen is None:
        frozen = check_archived_inputs()
    if actual is None:
        actual = archived_manifest()
    require(frozen == actual, "frozen inputs or derived graph drifted")
    if index is None:
        index = build()
    _validate_header(receipt, frozen, index)

    expected_jobs = list(jobs())
    require(len(expected_jobs) == 240, "job contract changed")
    questions = json.loads((HERE / "questions120.json").read_bytes())
    gold = json.loads((HERE / "gold.json").read_bytes())
    require([row["id"] for row in questions] == [job[0] for job in expected_jobs[::2]],
            "question order drifted")

    judgments = {}
    for sequence, (row, expected) in enumerate(zip(receipt["rows"], expected_jobs), 1):
        qid, question, arm = expected
        require(isinstance(row, dict) and set(row) == ROW_KEYS, f"row {sequence} fields")
        require(type(row["sequence"]) is int and row["sequence"] == sequence, f"row {sequence} order")
        require(row["id"] == qid and row["arm"] == arm, f"row {sequence} identity/arm")
        require(type(row["retrievalUs"]) is int and row["retrievalUs"] >= 1,
                f"row {sequence} retrieval time")

        request, evidence = prepare(index, question, arm)
        require(row["selected"] == evidence["selected"], f"row {sequence} candidate mismatch")
        require(row["chains"] == evidence["chains"], f"row {sequence} chain mismatch")
        try:
            api.validate_call(row, request)
        except (KeyError, TypeError, ValueError) as error:
            raise VerificationError(f"row {sequence} provider record: {error}") from error
        require((qid, arm) not in judgments, f"duplicate question/arm {qid}/{arm}")
        judgments[(qid, arm)] = judge(row["raw"], row["selected"], gold[qid])

    require(set(judgments) == {(qid, arm) for qid in gold for arm in ("rag", "graph")},
            "paired question coverage")
    pairs = {
        qid: (judgments[(qid, "rag")] == "correct", judgments[(qid, "graph")] == "correct")
        for qid in sorted(gold)
    }
    by_kind = {}
    for kind in sorted({item["kind"] for item in gold.values()}):
        selected_pairs = [pairs[qid] for qid in pairs if gold[qid]["kind"] == kind]
        by_kind[kind] = mcnemar(selected_pairs)
    primary_kind = frozen["primary"]
    require(primary_kind in by_kind, "primary endpoint missing from gold")

    rows = receipt["rows"]
    return {
        "verified": True,
        "receiptSha256": api.sha(encoded) if encoded is not None else None,
        "protocol": receipt["protocol"],
        "model": receipt["model"],
        "endpoint": receipt["endpoint"],
        "freezeSha256": receipt["freeze"],
        "documents": frozen["documents"],
        "clauses": frozen["clauses"],
        "facts": frozen["facts"],
        "questions": len(pairs),
        "calls": len(rows),
        "arms": {
            arm: _summary(rows, judgments, arm) for arm in ("rag", "graph")
        },
        "estimatedCnyTotal": round(api.estimate(rows), 6),
        "mcnemar": {
            "alpha": frozen["alpha"],
            "primaryKind": primary_kind,
            "primary": by_kind[primary_kind],
            "overall": mcnemar(list(pairs.values())),
            "byKind": by_kind,
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        if args.report is not None and args.report.resolve() == args.receipt.resolve():
            raise VerificationError("report path must differ from receipt path")
        receipt, encoded = load_receipt(args.receipt)
        report = verify(receipt, encoded=encoded)
        output = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        if args.report is not None:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(output, encoding="utf-8")
        print(output, end="")
    except (OSError, VerificationError) as error:
        print(f"VERIFY_BENCHMARK_V2_FAILED: {error}", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
