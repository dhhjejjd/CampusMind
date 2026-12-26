"""Recount a historical synthetic experiment. Never call the model or expose text."""

import argparse
import hashlib
import json
import math
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "rag_deepseek_20261226.json"
QUESTIONS = HERE / "questions30.json"
RAW_HASH = "ac9fdbc5b564b7444209f9791e88c31524786f98c6910fe6d41af8b22fc288a8"
ARCHIVE_HASH = "7ca06644467f6b7a64ebcb3d9b242af6b6e45360bae047448e14086e004d2ced"
MODES = ("rag", "graphrag")


def project(raw):
    """Only project the known historical file. Do not accept arbitrary responses."""
    if hashlib.sha256(raw).hexdigest() != RAW_HASH:
        raise ValueError("historical source mismatch")
    src = json.loads(raw)
    pairs = []
    for a, b in zip(*(src["results"][m]["per_question"] for m in MODES), strict=True):
        pair = {"id": a["id"], "must_abstain": a["must_abstain"]}
        if any(a[k] != b[k] for k in pair):
            raise ValueError("unpaired data")
        for mode, row in zip(MODES, (a, b)):
            pair[mode] = {k: row[k] for k in (
                "correct", "citation_traceability", "error", "latency_ms", "citation_refs", "source_count"
            )}
            pair[mode]["response_sha256_prefix16"] = row["response_sha256"]
        pairs.append(pair)
    return {
        "kind": "historical-synthetic-service-run-with-substitutions",
        "original_sha256": RAW_HASH,
        "utc": src["utc"],
        "dataset_sha256": src["dataset_sha256"],
        "model_reported_by_operator": src["model_reported_by_operator"],
        "modes": src["modes"],
        "scope": [
            "Local test server configured for DeepSeek generation. No provider receipts or pinned model revision.",
            "256-dimensional lexical hashing, overlap reranker, in-memory vector search and NetworkX graph.",
            "Stub identity and Redis. Conditional line splitting. No Qdrant, Neo4j or production isolation test.",
            "RAG then hybrid in fixed blocks. Client latency in ms, including failed requests.",
            "Stored lexical verdicts only. No source text, raw answers, independent blind test or student outcomes.",
        ],
        "pairs": pairs,
    }


def metrics(pairs, mode):
    rows = [p[mode] for p in pairs]
    answerable = [p[mode] for p in pairs if not p["must_abstain"]]
    refusals = [p[mode] for p in pairs if p["must_abstain"]]
    times = sorted(r["latency_ms"] for r in rows)
    return {
        "n": len(rows),
        "correct": sum(r["correct"] for r in rows),
        "accuracy": round(statistics.mean(r["correct"] for r in rows), 4),
        "wrong_ids": [p["id"] for p in pairs if not p[mode]["correct"]],
        "errors": {p["id"]: p[mode]["error"] for p in pairs if p[mode]["error"]},
        "citation_hits_total": [sum(r["citation_traceability"] for r in answerable), len(answerable)],
        "refusal_hits_total": [sum(r["correct"] for r in refusals), len(refusals)],
        "refusals_with_citations": sum(bool(r["citation_refs"]) for r in refusals),
        "mean_ms": round(statistics.mean(times), 2),
        "p95_ms": times[math.ceil(0.95 * len(times)) - 1],
    }


def recount(raw, questions):
    raw = raw.replace(b"\r\n", b"\n")
    questions = questions.replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != ARCHIVE_HASH:
        raise ValueError("archived evidence changed")
    receipt = json.loads(raw)
    if hashlib.sha256(questions).hexdigest() != receipt["dataset_sha256"]:
        raise ValueError("frozen questions changed")
    pairs = receipt["pairs"]
    for p, q in zip(pairs, json.loads(questions)["questions"], strict=True):
        if p["id"] != q["id"] or p["must_abstain"] != q["must_abstain"]:
            raise ValueError("unmatched question")
    return {
        "kind": "offline-historical-recount",
        **{mode: metrics(pairs, mode) for mode in MODES},
        "both_responded": sum(not (p["rag"]["error"] or p["graphrag"]["error"]) for p in pairs),
        "different_valid_verdicts": [p["id"] for p in pairs if not (p["rag"]["error"] or p["graphrag"]["error"])
                                     and p["rag"]["correct"] != p["graphrag"]["correct"]],
        "different_verdicts": [p["id"] for p in pairs if p["rag"]["correct"] != p["graphrag"]["correct"]],
        "scope": receipt["scope"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="optional original receipt, for local comparison only")
    options = parser.parse_args()
    data = ARCHIVE.read_bytes()
    if options.source and project(options.source.read_bytes()) != json.loads(data):
        raise ValueError("inconsistent historical projection")
    print(json.dumps(recount(data, QUESTIONS.read_bytes()), indent=2))
