"""Freeze the V3 questions, labels, protocol, corpus and retrieval sources."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unicodedata

HERE = Path(__file__).resolve().parent
V2 = HERE.parent / "benchmark_v2"
sys.path.insert(0, str(V2))
from build_graph_index import build

FILES = [
    "questions60.json",
    "gold.json",
    "scoring.py",
    "run_benchmark_v3.py",
    "verify_benchmark_v3.py",
    "freeze.py",
    "test_freeze.py",
    "test_verify_benchmark_v3.py",
    "README.md",
    "../deepseek_api.py",
    "../benchmark_v2/clauses.jsonl",
    "../benchmark_v2/sources.json",
    "../benchmark_v2/questions120.json",
    "../benchmark_v2/build_graph_index.py",
    "../benchmark_v2/freeze.json",
    "../benchmark_v2/runs/deepseek-benchmark-v2.json",
    "../../../ai-service/graph_index.py",
    "../../../ai-service/graph_index_v1.py",
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files():
    return {name: digest(HERE / name) for name in FILES}


def read_json(name):
    return json.loads((HERE / name).read_bytes())


def read_clauses():
    return [json.loads(line) for line in (V2 / "clauses.jsonl").read_text("utf8").splitlines()]


def normalized(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def validate(rows, documents, questions, gold):
    by_id = {row["clauseId"]: row for row in rows}
    if len(rows) != 1252 or len(by_id) != 1252 or len(documents) != 50:
        raise ValueError("frozen corpus shape")
    expected_ids = [f"v3-{index:03d}" for index in range(1, 61)]
    if ([row["id"] for row in questions] != expected_ids
            or any(set(row) != {"id", "question"} for row in questions)
            or any(not 2 <= len(row["question"]) <= 500 for row in questions)):
        raise ValueError("question contract")
    if set(gold) != set(expected_ids) or len(gold) != 60:
        raise ValueError("gold contract")
    counts = {kind: sum(item["kind"] == kind for item in gold.values())
              for kind in ("cross", "boundary", "abstain")}
    if counts != {"cross": 30, "boundary": 15, "abstain": 15}:
        raise ValueError("kind balance")
    old = json.loads((V2 / "questions120.json").read_bytes())
    old_text = {normalized(row["question"]) for row in old}
    current_text = [normalized(row["question"]) for row in questions]
    if len(current_text) != len(set(current_text)) or old_text.intersection(current_text):
        raise ValueError("question overlap")
    for qid, item in gold.items():
        if set(item) != {"kind", "values", "refs"}:
            raise ValueError("gold fields " + qid)
        refs = item["refs"]
        if any(ref not in by_id for ref in refs) or len(refs) != len(set(refs)):
            raise ValueError("unknown or duplicate reference " + qid)
        documents_hit = {by_id[ref]["docId"] for ref in refs}
        if item["kind"] == "cross":
            if len(refs) not in (2, 3) or len(documents_hit) not in (2, 3):
                raise ValueError("cross-document contract " + qid)
        elif item["kind"] == "boundary":
            if len(refs) != 1:
                raise ValueError("boundary reference contract " + qid)
        elif item["kind"] == "abstain":
            if refs or item["values"]:
                raise ValueError("abstain must be empty " + qid)
        else:
            raise ValueError("unknown kind " + qid)
        if item["kind"] != "abstain" and not item["values"]:
            raise ValueError("missing answer " + qid)


def manifest():
    rows = read_clauses()
    documents = json.loads((V2 / "sources.json").read_bytes())
    questions = read_json("questions60.json")
    gold = read_json("gold.json")
    validate(rows, documents, questions, gold)
    index = build()
    with TemporaryDirectory() as directory:
        graph_sha = index.to_json(Path(directory) / "graph.json")
    return {
        "protocol": "policy-adaptive-v3",
        "files": files(),
        "documents": len(documents),
        "clauses": len(index.clauses),
        "facts": len(index.triples),
        "graphSha256": graph_sha,
        "questions": 60,
        "arms": ["bm25", "graph_v1", "adaptive_v2"],
        "primary": "cross",
        "alpha": 0.05,
        "costCapCny": 1.5,
    }


def check_inputs():
    saved = read_json("freeze.json")
    if saved != manifest():
        raise ValueError("v3 frozen inputs or derived graph drifted")
    return saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    actual = manifest()
    if args.verify:
        if check_inputs() != actual:
            raise ValueError("v3 frozen inputs or derived graph drifted")
    else:
        with (HERE / "freeze.json").open("xb") as output:
            output.write((json.dumps(actual, ensure_ascii=False, indent=2) + "\n").encode())
    print(json.dumps(actual, ensure_ascii=False))
