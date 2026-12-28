"""Offline byte verification and paired statistics for benchmark-v3."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys

from freeze import HERE, V2, check_inputs
sys.path.insert(0, str(V2))
sys.path.insert(0, str(HERE.parent))
from build_graph_index import build
from run_benchmark_v3 import ARMS, COST_CAP_CNY, jobs, prepare
from scoring import judge, latency, mcnemar
import deepseek_api as api

DEFAULT_RECEIPT = HERE / "runs" / "deepseek-benchmark-v3.json"
HEADER_KEYS = {
    "startedAt", "completedAt", "freeze", "model", "endpoint", "prices",
    "protocol", "candidateCount", "costCapCny", "rows",
}
ROW_KEYS = {
    "sequence", "id", "arm", "startedAt", "completedAt", "retrievalUs",
    "selected", "chains", "status", "model", "ms", "raw", "responseSha",
    "promptSha", "promptTokens", "outputTokens", "cacheHit", "cacheMiss",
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
    require(receipt["freeze"] == __import__("hashlib").sha256(
        (HERE / "freeze.json").read_bytes()).hexdigest(), "freeze digest mismatch")
    require(receipt["costCapCny"] == COST_CAP_CNY == frozen["costCapCny"],
            "cost cap mismatch")
    require(type(receipt["candidateCount"]) is int
            and receipt["candidateCount"] == len(index.clauses) == frozen["clauses"],
            "candidate count mismatch")
    started = _timestamp(receipt["startedAt"], "startedAt")
    completed = _timestamp(receipt["completedAt"], "completedAt")
    require(completed > started, "receipt completes before it starts")
    require(isinstance(receipt["rows"], list) and len(receipt["rows"]) == 180,
            "receipt must contain exactly 180 rows")
    return started, completed


def _summary(rows, judgments, gold, arm):
    arm_rows = [row for row in rows if row["arm"] == arm]
    counts = Counter(judgments[(row["id"], arm)] for row in arm_rows)
    abstain = [row for row in arm_rows if gold[row["id"]]["kind"] == "abstain"]
    zero_citation = sum(judgments[(row["id"], arm)] == "correct" for row in abstain)
    correct = counts["correct"]
    return {
        "correct": correct,
        "total": len(arm_rows),
        "accuracy": round(correct / len(arm_rows), 6),
        "wrongEvidence": counts["wrong-evidence"],
        "outcomes": dict(sorted(counts.items())),
        "abstainZeroCitation": zero_citation,
        "abstainTotal": len(abstain),
        "abstainZeroCitationRate": round(zero_citation / len(abstain), 6),
        "latency": latency(arm_rows),
        "tokens": {
            "prompt": sum(row["promptTokens"] for row in arm_rows),
            "output": sum(row["outputTokens"] for row in arm_rows),
            "cacheHit": sum(row["cacheHit"] for row in arm_rows),
            "cacheMiss": sum(row["cacheMiss"] for row in arm_rows),
        },
        "estimatedCny": round(api.estimate(arm_rows), 6),
    }


def _comparison(judgments, gold, reference, primary_kind, alpha):
    pairs = {
        qid: (
            judgments[(qid, reference)] == "correct",
            judgments[(qid, "adaptive_v2")] == "correct",
        )
        for qid in sorted(gold)
    }
    by_kind = {
        kind: mcnemar([
            pairs[qid] for qid in pairs if gold[qid]["kind"] == kind
        ])
        for kind in sorted({item["kind"] for item in gold.values()})
    }
    return {
        "alpha": alpha,
        "primaryKind": primary_kind,
        "primary": by_kind[primary_kind],
        "overall": mcnemar(list(pairs.values())),
        "byKind": by_kind,
    }


def verify(receipt, *, encoded=None, index=None, frozen=None, actual=None):
    if frozen is None:
        frozen = check_inputs()
    if actual is None:
        from freeze import manifest
        actual = manifest()
    require(frozen == actual, "frozen inputs or derived graph drifted")
    if index is None:
        index = build()
    header_started, header_completed = _validate_header(receipt, frozen, index)

    expected_jobs = list(jobs())
    require(len(expected_jobs) == 180, "job contract changed")
    questions = json.loads((HERE / "questions60.json").read_bytes())
    gold = json.loads((HERE / "gold.json").read_bytes())
    require([row["id"] for row in questions] == [job[0] for job in expected_jobs[::3]],
            "question order drifted")

    judgments = {}
    prompt_sets = {}
    previous_completed = None
    for sequence, (row, expected) in enumerate(zip(receipt["rows"], expected_jobs), 1):
        qid, question, arm = expected
        require(isinstance(row, dict) and set(row) == ROW_KEYS, f"row {sequence} fields")
        require(type(row["sequence"]) is int and row["sequence"] == sequence,
                f"row {sequence} order")
        require(row["id"] == qid and row["arm"] == arm, f"row {sequence} identity/arm")
        started = _timestamp(row["startedAt"], f"row {sequence} startedAt")
        completed = _timestamp(row["completedAt"], f"row {sequence} completedAt")
        require(started >= header_started and completed >= started, f"row {sequence} timestamp")
        if previous_completed is not None:
            require(started > previous_completed, f"row {sequence} timestamp order")
        previous_completed = completed
        require(type(row["retrievalUs"]) is int and row["retrievalUs"] >= 1,
                f"row {sequence} retrieval time")

        request, evidence = prepare(index, question, arm)
        require(row["selected"] == evidence["selected"], f"row {sequence} candidate mismatch")
        require(row["chains"] == evidence["chains"], f"row {sequence} chain mismatch")
        try:
            api.validate_call(row, request)
        except (KeyError, TypeError, ValueError) as error:
            raise VerificationError(f"row {sequence} provider record: {error}") from error
        prompt_sets.setdefault(qid, {})[arm] = row["promptSha"]
        require((qid, arm) not in judgments, f"duplicate question/arm {qid}/{arm}")
        judgments[(qid, arm)] = judge(row["raw"], row["selected"], gold[qid])

    require(header_completed > previous_completed, "receipt completion timestamp order")
    require(set(judgments) == {(qid, arm) for qid in gold for arm in ARMS},
            "three-arm question coverage")
    require(all(set(prompts) == set(ARMS) for prompts in prompt_sets.values()),
            "arm coverage before prompt comparison")
    all_distinct = sum(len(set(prompts.values())) == len(ARMS)
                       for prompts in prompt_sets.values())
    pairwise = {
        "graph_v1_vs_bm25": sum(
            prompts["graph_v1"] != prompts["bm25"] for prompts in prompt_sets.values()),
        "adaptive_v2_vs_graph_v1": sum(
            prompts["adaptive_v2"] != prompts["graph_v1"]
            for prompts in prompt_sets.values()),
        "adaptive_v2_vs_bm25": sum(
            prompts["adaptive_v2"] != prompts["bm25"] for prompts in prompt_sets.values()),
    }
    require(pairwise["graph_v1_vs_bm25"] == len(gold),
            "graph_v1 promptSha collapsed into BM25")
    require(pairwise["adaptive_v2_vs_graph_v1"] == len(gold),
            "adaptive_v2 promptSha collapsed into graph_v1")
    primary_cross = [qid for qid, item in gold.items() if item["kind"] == "cross"]
    require(all(prompt_sets[qid]["adaptive_v2"] != prompt_sets[qid]["bm25"]
                for qid in primary_cross),
            "primary cross adaptive_v2 promptSha collapsed into BM25")

    rows = receipt["rows"]
    primary_kind = frozen["primary"]
    report = {
        "verified": True,
        "receiptSha256": api.sha(encoded) if encoded is not None else None,
        "protocol": receipt["protocol"],
        "model": receipt["model"],
        "endpoint": receipt["endpoint"],
        "freezeSha256": receipt["freeze"],
        "documents": frozen["documents"],
        "clauses": frozen["clauses"],
        "facts": frozen["facts"],
        "questions": len(gold),
        "calls": len(rows),
        "promptSha": {
            "arms": list(ARMS),
            "questionsWithThreeDistinctArms": all_distinct,
            "pairwiseDifferences": pairwise,
            "adaptiveV2EqualsBm25Questions": sorted(
                qid for qid, prompts in prompt_sets.items()
                if prompts["adaptive_v2"] == prompts["bm25"]),
        },
        "arms": {arm: _summary(rows, judgments, gold, arm) for arm in ARMS},
        "estimatedCnyTotal": round(api.estimate(rows), 6),
        "costCapCny": COST_CAP_CNY,
        "mcnemar": {
            "adaptive_v2_vs_bm25": _comparison(
                judgments, gold, "bm25", primary_kind, frozen["alpha"]),
            "adaptive_v2_vs_graph_v1": _comparison(
                judgments, gold, "graph_v1", primary_kind, frozen["alpha"]),
        },
    }
    require(report["estimatedCnyTotal"] <= COST_CAP_CNY, "estimated cost exceeds cap")
    return report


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
        print(f"VERIFY_BENCHMARK_V3_FAILED: {error}", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
