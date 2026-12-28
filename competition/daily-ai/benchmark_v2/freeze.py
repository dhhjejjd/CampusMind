"""Bind source texts, the graph, blinded requests and separate answer key before collection."""
from __future__ import annotations

from collections import Counter
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from build_graph_index import HERE, build, read_clauses

FILES = ["clauses.jsonl", "sources.json", "questions120.json", "gold.json", "build_graph_index.py",
         "run_benchmark_v2.py", "scoring.py", "freeze.py", "../deepseek_api.py", "../../../ai-service/graph_index.py"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files():
    return {name: digest(HERE / name) for name in FILES}


def check_inputs():
    saved = json.loads((HERE / "freeze.json").read_bytes())
    if saved["files"] != files():
        raise ValueError("frozen data or protocol drift")
    return saved


def validate(rows, documents, questions, gold):
    by_id = {c["clauseId"]: c for c in rows}
    titles = {(d["scope"], d["title"], d["year"]) for d in documents}
    if not (len(documents) == len(titles) == len(set(c["docId"] for c in rows)) >= 15
            and len(rows) == len(by_id) and len({c["text"] for c in rows}) >= 1000
            and sum(c["article"].endswith("条") for c in rows) >= 1000):
        raise ValueError("independent document or article count")
    for d in documents:
        clauses = [c for c in rows if c["docId"] == d["docId"]]
        blob = "".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) + "\n" for c in clauses)
        if (len(clauses) != d["count"] or len(set(c["article"] for c in clauses)) != d["count"]
                or hashlib.sha256(blob.encode()).hexdigest() != d["clausesSha256"]
                or not d["url"].startswith("https://") or len(d["rawSha256"]) != 64):
            raise ValueError("document provenance " + d["docId"])
    if (len(questions) != 120 or len(set(q["question"] for q in questions)) != 120
            or any(set(q) != {"id", "question"} for q in questions)
            or len(gold) != 120 or set(gold) != {q["id"] for q in questions}
            or Counter(q["kind"] for q in gold.values()) != {"cross": 60, "boundary": 30, "abstain": 30}):
        raise ValueError("question contract")
    for k, item in gold.items():
        refs = item["refs"]
        distinct = {by_id[r]["docId"] for r in refs}
        if item["kind"] == "cross" and len(distinct) not in (2, 3):
            raise ValueError("not cross-document " + k)
        if bool(refs) != bool(item["values"]) or bool(refs) == (item["kind"] == "abstain"):
            raise ValueError("missing or unexpected answer " + k)


def manifest():
    index = build()
    rows = list(index.clauses.values())
    docs, questions, gold = [json.loads((HERE / name).read_bytes())
                             for name in ["sources.json", "questions120.json", "gold.json"]]
    # Provenance hashes bind the raw clauses captured from the sources. The
    # index enriches those rows with policyTitle/policyScope, so hashing the
    # enriched copies would reject every valid source document.
    validate(read_clauses(), docs, questions, gold)
    with TemporaryDirectory() as directory:
        graph = index.to_json(Path(directory) / "index.json")
    return dict(protocol="policy-paired-v2", files=files(), documents=len(docs), clauses=len(rows),
                articles=sum(c["article"].endswith("条") for c in rows), facts=len(index.triples),
                graphSha256=graph, questions=120, primary="cross", alpha=0.05)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    actual = manifest()
    if args.verify:
        if check_inputs() != actual:
            raise ValueError("derived graph or manifest drift")
    else:
        with (HERE / "freeze.json").open("xb") as f:
            f.write((json.dumps(actual, ensure_ascii=False, indent=2) + "\n").encode())
    print(json.dumps(actual, ensure_ascii=False))
