#!/usr/bin/env python3
"""Offline verifier for the frozen natural-language holdout receipt.

This program never calls a model or a network. It reports lexical screening
only. Human semantic adjudication is deliberately outside this gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ABSTAIN_TYPES = {"must_abstain"}
SECRET_RE = re.compile(
    r"(?i)(?:bearer\s+[a-z0-9._~-]{12,}|(?:api[_-]?key|access[_-]?token|secret)\s*[:=])"
)
ABSOLUTE_PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]|/(?:Users|home|private|tmp)/)")


def fail(message: str) -> None:
    raise SystemExit("VERIFY_HOLDOUT_FAILED: " + message)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def p95(values: list[int | float]) -> int | float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)] if ordered else 0


def load_frozen() -> tuple[dict, list[dict], set[str]]:
    freeze = json.loads((ROOT / "freeze.json").read_text(encoding="utf-8"))
    questions = json.loads(
        (ROOT / "questions40.json").read_text(encoding="utf-8")
    )["questions"]
    if len(questions) != 40:
        fail("question count")
    if digest(ROOT / "questions40.json") != freeze["questionsSha256"]:
        fail("questions hash")
    chunk_ids: set[str] = set()
    for name, expected in freeze["corpus"].items():
        path = ROOT / "corpus" / name
        if not path.is_file() or digest(path) != expected:
            fail("corpus hash " + name)
        stem = Path(name).stem
        import sys
        sys.path.insert(0, str(ROOT.parents[2] / "ai-service"))
        import content
        chunk_ids.update(
            f"{stem}-{i}" for i, _ in enumerate(content.chunks("md", path.read_bytes()))
        )
    return freeze, questions, chunk_ids


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, default=ROOT / "receipt.json")
    args = parser.parse_args()

    freeze, questions, chunk_ids = load_frozen()
    if not args.receipt.is_file():
        fail("receipt missing")
    receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
    serialized = json.dumps(receipt, ensure_ascii=False)
    if SECRET_RE.search(serialized):
        fail("credential-like receipt")
    if ABSOLUTE_PATH_RE.search(serialized):
        fail("absolute path in receipt")
    if receipt.get("datasetId") != freeze["datasetId"]:
        fail("dataset id")
    if receipt.get("frozenCommit") != freeze["frozenCommit"]:
        fail("frozen commit")
    if receipt.get("protocol") != "zero-tuning-one-shot":
        fail("protocol")
    if receipt.get("executionMode") != "module-level production-code replay":
        fail("execution mode")
    if receipt.get("pipeline", {}).get("httpServiceEndToEnd") is not False:
        fail("service boundary declaration")

    retrieval = receipt.get("retrieval", {})
    if retrieval.get("candidateDocuments") != sorted(freeze["corpus"]):
        fail("candidate document scope")
    if retrieval.get("oracleFiltering") is not False:
        fail("oracle filtering declaration")
    if retrieval.get("questionSourceIdsUsed") is not False:
        fail("question sourceIds declaration")
    if "parse_triples" not in str(retrieval.get("graphImplementation", "")):
        fail("GraphRAG extraction path")
    if "rank_edges" not in str(retrieval.get("graphImplementation", "")):
        fail("GraphRAG ranking path")

    rows = receipt.get("rows")
    if not isinstance(rows, list) or len(rows) != 80:
        fail("paired row count")
    qmap = {q["id"]: q for q in questions}
    arms = {"rag": [], "graph": []}
    by_question: dict[str, list[dict]] = {}
    for row in rows:
        if row.get("status") != 200:
            fail("non-200 row")
        qid = row.get("id")
        arm = row.get("arm")
        if qid not in qmap or arm not in arms:
            fail("row identity")
        selected = row.get("selected")
        if not isinstance(selected, list) or not selected:
            fail("empty selected context")
        if any(chunk not in chunk_ids for chunk in selected):
            fail("selected chunk outside frozen corpus")
        arms[arm].append(row)
        by_question.setdefault(qid, []).append(row)

    if any(len(values) != 40 for values in arms.values()):
        fail("arm count")
    if set(by_question) != set(qmap) or any(len(values) != 2 for values in by_question.values()):
        fail("question pairing")

    ordered = sorted(rows, key=lambda row: int(row.get("sequence", 0)))
    if [int(row.get("sequence", 0)) for row in ordered] != list(range(1, 81)):
        fail("execution sequence")
    for index in range(0, 80, 2):
        expected = ("rag", "graph") if (index // 2) % 2 == 0 else ("graph", "rag")
        if tuple(row["arm"] for row in ordered[index : index + 2]) != expected:
            fail("non-interleaved execution")

    metrics: dict[str, dict] = {}
    for arm, values in arms.items():
        answerable = [row for row in values if qmap[row["id"]]["type"] == "answerable"]
        multi_hop = [
            row for row in answerable if qmap[row["id"]]["category"] == "multi_hop"
        ]
        refusals = [row for row in values if qmap[row["id"]]["type"] in ABSTAIN_TYPES]
        if len(answerable) != 30 or len(multi_hop) != 15 or len(refusals) != 10:
            fail("question category counts")
        refusal_ok = sum(bool(row.get("abstained")) and not row.get("cited") for row in refusals)
        input_tokens = sum(int(row.get("promptTokens", 0)) for row in values)
        output_tokens = sum(int(row.get("outputTokens", 0)) for row in values)
        metrics[arm] = {
            "screenedAccuracy": round(
                sum(bool(row.get("expectedCheck")) for row in answerable) / 30, 4
            ),
            "multiHopScreenedAccuracy": round(
                sum(bool(row.get("expectedCheck")) for row in multi_hop) / 15, 4
            ),
            "refusalZeroCitationRate": round(refusal_ok / 10, 4),
            "p95Ms": p95([int(row["ms"]) for row in values]),
            "inputTokens": input_tokens,
            "outputTokens": output_tokens,
            "estimatedCostCny": round((2 * input_tokens + 8 * output_tokens) / 1_000_000, 8),
        }

    usage = receipt.get("usage", {})
    if int(usage.get("calls", -1)) != 100:
        fail("call count")
    if int(usage.get("p95AnswerMs", -1)) != p95([int(row["ms"]) for row in rows]):
        fail("overall p95")
    expected_cost = round(
        (2 * int(usage.get("inputTokens", 0)) + 8 * int(usage.get("outputTokens", 0)))
        / 1_000_000,
        8,
    )
    if float(usage.get("estimatedCostCny", -1)) != expected_cost:
        fail("overall cost")

    report = {
        "status": "VERIFIED",
        "datasetId": freeze["datasetId"],
        "frozenCommit": freeze["frozenCommit"],
        "screenDefinition": "expectedFactGroups + ai-service/knowledge.py citation gate",
        "semanticReview": "not performed by this offline verifier",
        "metrics": metrics,
        "multiHopNetDeltaGraphMinusRag": round(
            metrics["graph"]["multiHopScreenedAccuracy"]
            - metrics["rag"]["multiHopScreenedAccuracy"],
            4,
        ),
        "p95MsAll": p95([int(row["ms"]) for row in rows]),
        "estimatedCostCnyAll": float(usage["estimatedCostCny"]),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
