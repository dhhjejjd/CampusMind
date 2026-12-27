#!/usr/bin/env python3
"""Offline audit for the frozen natural-language holdout receipt.

The receipt is historical evidence. This verifier independently checks the
stored citations and lexical fact groups, then checks whether the two arms
actually received different prompts. A receipt with identical paired prompts
is retained for audit but is deliberately ineligible for a GraphRAG gain.
No model or network is called here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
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


def _ai_service_root() -> Path:
    """Find ai-service after the holdout directory is archived or moved."""
    for parent in (ROOT, *ROOT.parents):
        candidate = parent / "ai-service"
        if (candidate / "content.py").is_file():
            return candidate
    fail("ai-service directory not found")
    raise AssertionError


def load_frozen() -> tuple[dict, list[dict], dict[str, dict]]:
    freeze = json.loads((ROOT / "freeze.json").read_text(encoding="utf-8"))
    questions = json.loads(
        (ROOT / "questions40.json").read_text(encoding="utf-8")
    )["questions"]
    if len(questions) != 40:
        fail("question count")
    if digest(ROOT / "questions40.json") != freeze["questionsSha256"]:
        fail("questions hash")
    chunks: dict[str, dict] = {}
    service = _ai_service_root()
    if str(service) not in sys.path:
        sys.path.insert(0, str(service))
    import content

    for name, expected in freeze["corpus"].items():
        path = ROOT / "corpus" / name
        if not path.is_file() or digest(path) != expected:
            fail("corpus hash " + name)
        stem = Path(name).stem
        for i, chunk in enumerate(content.chunks("md", path.read_bytes())):
            chunks[f"{stem}-{i}"] = {
                "id": f"{stem}-{i}",
                "doc": name,
                **chunk,
            }
    return freeze, questions, chunks


def _contains_fact_groups(answer: str, groups: list[list[str]]) -> bool:
    """Use the frozen lexical screen without trusting the receipt's verdict."""
    normalized = re.sub(r"\s+", "", answer or "").lower()
    return all(
        any(re.sub(r"\s+", "", str(term)).lower() in normalized for term in group)
        for group in groups
    )


def _source_rows(selected: list[str], chunks: dict[str, dict]) -> list[dict]:
    return [
        {
            "ref": index,
            "chunk": chunks[chunk_id]["id"],
            "document": chunks[chunk_id]["doc"],
            "version": 1,
            "location": chunks[chunk_id]["location"],
            "heading": chunks[chunk_id]["heading"],
            "text": chunks[chunk_id]["text"],
        }
        for index, chunk_id in enumerate(selected, 1)
    ]


def _independent_verdict(row: dict, question: dict, chunks: dict[str, dict]) -> tuple[str, str]:
    """Return (verdict, reason) from stored answer and sources only."""
    selected = row.get("selected")
    if not isinstance(selected, list) or not selected or any(x not in chunks for x in selected):
        return "unverifiable", "invalid selected context"
    if row.get("error"):
        return "unverifiable", "runner error: " + str(row["error"])
    cited = row.get("cited")
    if not isinstance(cited, list) or any(not isinstance(x, int) for x in cited):
        return "unverifiable", "invalid citation list"
    try:
        service = _ai_service_root()
        if str(service) not in sys.path:
            sys.path.insert(0, str(service))
        import knowledge

        checked = knowledge.verify_answer(row.get("answer", ""), _source_rows(selected, chunks))
    except Exception as exc:  # Stored failures are evidence gaps, never a pass.
        return "unverifiable", "citation gate: " + type(exc).__name__
    actual_cited = [int(source["ref"]) for source in checked.get("sources", [])]
    if actual_cited != cited:
        return "unverifiable", "citation list differs from citation gate"
    if question["type"] == "must_abstain":
        if checked.get("abstained") and not cited:
            return "correct", "refusal with zero citations"
        return "incorrect", "refusal contract failed"
    if checked.get("abstained") or not cited:
        return "incorrect", "answerable question was refused"
    if _contains_fact_groups(row.get("answer", ""), question.get("requiredFactGroups", [])):
        return "correct", "citation and frozen fact groups verified"
    return "incorrect", "required fact group missing"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, default=ROOT / "receipt.json")
    parser.add_argument(
        "--require-valid",
        action="store_true",
        help="fail when the archived paired prompts are not a valid comparison",
    )
    args = parser.parse_args()

    freeze, questions, chunks = load_frozen()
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
        if any(chunk not in chunks for chunk in selected):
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

    qmap = {q["id"]: q for q in questions}
    for pair_id, pair_rows in by_question.items():
        pair_rows.sort(key=lambda row: row["arm"])
    integrity_pairs = []
    for question_id in sorted(by_question):
        pair = {row["arm"]: row for row in by_question[question_id]}
        for arm in ("rag", "graph"):
            prompt_sha = pair[arm].get("promptSha")
            if not isinstance(prompt_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", prompt_sha):
                fail("invalid promptSha")
        same_prompt = pair["rag"].get("promptSha") == pair["graph"].get("promptSha")
        same_selected = pair["rag"].get("selected") == pair["graph"].get("selected")
        integrity_pairs.append(
            {
                "id": question_id,
                "samePromptSha": same_prompt,
                "sameSelected": same_selected,
                "sameStoredInput": same_prompt and same_selected,
            }
        )
    invalid_pairs = [p["id"] for p in integrity_pairs if p["sameStoredInput"]]
    control_valid = not invalid_pairs

    metrics: dict[str, dict] = {}
    for arm, values in arms.items():
        answerable = [row for row in values if qmap[row["id"]]["type"] == "answerable"]
        multi_hop = [
            row for row in answerable if qmap[row["id"]]["category"] == "multi_hop"
        ]
        refusals = [row for row in values if qmap[row["id"]]["type"] in ABSTAIN_TYPES]
        if len(answerable) != 30 or len(multi_hop) != 15 or len(refusals) != 10:
            fail("question category counts")
        verdicts = {
            row["id"] + ":" + str(row["sequence"]): _independent_verdict(
                row, qmap[row["id"]], chunks
            )
            for row in values
        }
        correct = sum(verdict == "correct" for verdict, _ in verdicts.values())
        validated = sum(verdict != "unverifiable" for verdict, _ in verdicts.values())
        unverifiable = len(values) - validated
        refusal_ok = sum(
            verdicts[row["id"] + ":" + str(row["sequence"])][0] == "correct"
            for row in refusals
        )
        input_tokens = sum(int(row.get("promptTokens", 0)) for row in values)
        output_tokens = sum(int(row.get("outputTokens", 0)) for row in values)
        reasons = {}
        for verdict, reason in verdicts.values():
            if verdict == "unverifiable":
                reasons[reason] = reasons.get(reason, 0) + 1
        metrics[arm] = {
            "screenedAccuracy": None if unverifiable else round(correct / len(values), 4),
            "validatedCorrect": correct,
            "validatedRows": validated,
            "unverifiableRows": unverifiable,
            "verifiability": "complete" if not unverifiable else "incomplete",
            "unverifiableReasons": reasons,
            "receiptExpectedCheckIgnored": True,
            "multiHopScreenedAccuracy": None,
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

    if control_valid:
        for arm, values in arms.items():
            multi_hop = [row for row in values if qmap[row["id"]]["category"] == "multi_hop"]
            if any(_independent_verdict(row, qmap[row["id"]], chunks)[0] == "unverifiable" for row in multi_hop):
                metrics[arm]["multiHopScreenedAccuracy"] = None
            else:
                metrics[arm]["multiHopScreenedAccuracy"] = round(
                    sum(_independent_verdict(row, qmap[row["id"]], chunks)[0] == "correct" for row in multi_hop) / len(multi_hop), 4
                )

    all_verifiable = all(item["unverifiableRows"] == 0 for item in metrics.values())
    report = {
        "status": (
            "VERIFIED" if control_valid and all_verifiable
            else "ARCHIVED_INVALID_CONTROL" if not control_valid
            else "INCOMPLETE_EVIDENCE"
        ),
        "datasetId": freeze["datasetId"],
        "frozenCommit": freeze["frozenCommit"],
        "screenDefinition": "expectedFactGroups + ai-service/knowledge.py citation gate",
        "semanticReview": "not performed by this offline verifier",
        "control": {
            "validForComparativeGain": control_valid,
            "pairedQuestions": len(integrity_pairs),
            "samePromptShaPairs": sum(p["samePromptSha"] for p in integrity_pairs),
            "sameSelectedPairs": sum(p["sameSelected"] for p in integrity_pairs),
            "invalidControlQuestionIds": invalid_pairs,
            "promptShaDefinition": "sha256(canonical JSON of the complete request payload, including question, sources and graph)",
            "selectedDefinition": "ordered chunk IDs supplied as sources to the request payload",
            "rule": "same promptSha and selected context makes a pair ineligible for gain",
        },
        "metrics": metrics,
        "multiHopNetDeltaGraphMinusRag": (
            round(metrics["graph"]["multiHopScreenedAccuracy"] - metrics["rag"]["multiHopScreenedAccuracy"], 4)
            if control_valid and metrics["graph"]["multiHopScreenedAccuracy"] is not None and metrics["rag"]["multiHopScreenedAccuracy"] is not None
            else None
        ),
        "p95MsAll": p95([int(row["ms"]) for row in rows]),
        "estimatedCostCnyAll": float(usage["estimatedCostCny"]),
    }
    if args.require_valid:
        if not control_valid:
            fail("invalid comparative control: identical paired prompt and context")
        if not all_verifiable:
            fail("incomplete evidence: one or more rows cannot be independently verified")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
