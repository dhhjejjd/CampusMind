"""Reconstruct all 100 requests, graph edges and judgments without network access."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_holdout as run
from deepseek_api import MODEL, TARIFF, URL, estimate, payload, require, sha, validate_call

FROZEN = "49c665e1a3d2cf85bae95f15adcbcc981a96ef0b95a1c37aa65461be697d5fe2"


def check_controls(record):
    start = datetime.fromisoformat(record["startedAt"])
    finish = datetime.fromisoformat(record["completedAt"])
    require(start.tzinfo and finish.tzinfo and finish > start, "duration")
    rows = record["rows"]
    require(len(rows) == 80 and len(record["extraction"]) == 20, "incomplete run")
    pairs = defaultdict(dict)
    for row in rows:
        require(row["arm"] in {"rag", "graph"} and row["arm"] not in pairs[row["id"]], "duplicate arm")
        pairs[row["id"]][row["arm"]] = row
    require(len(pairs) == 40 and all(len(group) == 2 for group in pairs.values()), "unpaired")
    different = sum(g["rag"]["promptSha"] != g["graph"]["promptSha"] for g in pairs.values())
    require(different > 0, "identical controls")
    require(all(g["rag"]["edgeCount"] == 0 and g["graph"]["edgeCount"] > 0 for g in pairs.values()),
            "graph isolation")
    return different, sum(g["rag"]["selected"] != g["graph"]["selected"] for g in pairs.values())


def lexical(answer, groups):
    def normalize(text):
        return re.sub(r"\s", "", text).lower()
    plain = normalize(answer)
    return bool(groups) and all(any(normalize(v) in plain for v in group) for group in groups)


def stats(results):
    counts = Counter(key for key, result in results)
    require(counts == {"single_document_fact": 15, "multi_hop": 15, "must_abstain": 10}, "strata")
    return {key: sum(int(hit) for kind, hit in results if kind == key) for key in counts}


def verify(record):
    manifest, questions, chunks = run.frozen()
    require(record["frozenSha"] == sha((run.DATA / "freeze.json").read_bytes()) == FROZEN, "freeze")
    require(record["protocol"] == "natural-policy-corrected-v2" and record["datasetId"] == manifest["datasetId"],
            "wrong protocol")
    require(record["endpoint"] == URL and record["model"] == MODEL and record["prices"] == TARIFF
            and record["httpServiceEndToEnd"] is False, "provider metadata")
    changed, selected = check_controls(record)
    edges = []
    for chunk, row in zip(chunks, record["extraction"], strict=True):
        require(chunk["id"] == row["chunk"], "extraction provenance")
        validate_call(row, payload(run.EXTRACT, chunk["text"]))
        edges.extend(run.graph_edges(chunk, row["raw"]))
    gold = {q["id"]: q for q in questions}
    screens = defaultdict(list)
    failures = Counter()
    for n, (job, row) in enumerate(zip(run.pairs(questions), record["rows"], strict=True), 1):
        qid, question, arm = job
        require((row["id"], row["arm"], row["sequence"]) == (qid, arm, n), "pair order")
        request, sources, graph = run.prepare(question, chunks, edges, arm)
        require(row["selected"] == [s["chunk"] for s in sources], "retrieval drift")
        require(row["edgeCount"] == len(graph["edges"]), "edge count")
        if arm == "rag":
            require(graph == {"edges": [], "communities": []}, "graph leak")
        validate_call(row, request)
        decision = run.adjudicate(row["raw"], sources)
        require(all(row[k] == v for k, v in decision.items()), "verdict mismatch")
        if decision["error"]:
            failures[arm + "/" + decision["error"]] += 1
        item = gold[qid]
        if item["type"] == "must_abstain":
            success = decision["abstained"] and not decision["cited"]
        else:
            success = bool(decision["cited"]) and lexical(decision["answer"], item["requiredFactGroups"])
        screens[arm].append((item["category"], success))
    usage = record["extraction"] + record["rows"]
    ms = sorted(r["ms"] for r in record["rows"])
    duration = (datetime.fromisoformat(record["completedAt"]) - datetime.fromisoformat(record["startedAt"]))
    require(duration.total_seconds() * 1000 + len(usage) >= sum(r["ms"] for r in usage), "impossible duration")
    return {"promptDifferences": changed, "selectionDifferences": selected, "edges": len(edges),
            "screens": {k: stats(v) for k, v in screens.items()}, "rejected": dict(failures),
            "calls": len(usage), "p95Ms": ms[math.ceil(.95*len(ms))-1], "estimatedCny": estimate(usage),
            "phase": "published regression / lexical only"}


if __name__ == "__main__":
    path = HERE / "receipt.json"
    require(sha(path.read_bytes()) == (HERE / "receipt.sha256.txt").read_text().strip(), "receipt drift")
    print(json.dumps(verify(json.loads(path.read_bytes())), ensure_ascii=False, indent=2))
