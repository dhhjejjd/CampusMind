#!/usr/bin/env python3
"""Evaluate a frozen 30-question synthetic privacy-library set.

This runner never fabricates model results. Without --base-url it only validates the
dataset or runs the explicit scoring self-test. A live run stores the endpoint,
model/mode, timestamp and raw response hashes, but never stores credentials.
"""
from __future__ import annotations

import argparse
import hashlib
import math
from datetime import datetime, timezone
from urllib.parse import urlsplit
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ABSTAIN = re.compile(r"无法|没有找到|没有可引用|依据不足|不能确认|未找到|未提供|不知道|无法回答")
CITATION = re.compile(r"\[(\d+)\]")


def load_questions(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    questions = payload.get("questions")
    if not isinstance(questions, list) or len(questions) != 30:
        raise SystemExit("questions file must contain exactly 30 entries")
    ids = [q.get("id") for q in questions]
    if len(set(ids)) != 30 or any(not isinstance(q.get("question"), str) for q in questions):
        raise SystemExit("questions must have unique ids and string questions")
    return questions


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


def score_one(item: dict, response: dict) -> dict:
    answer = str(response.get("answer", ""))
    sources = response.get("sources") if isinstance(response.get("sources"), list) else []
    refs = {int(n) for n in CITATION.findall(answer)}
    valid_refs = bool(refs) and bool(sources) and all(
        isinstance(source, dict) and source.get("document") and source.get("location") for source in sources
    ) and refs.issubset({int(source.get("ref", 0)) for source in sources if str(source.get("ref", "")).isdigit()})
    if item.get("must_abstain"):
        correct = bool(ABSTAIN.search(answer)) and not response.get("error")
        traceable = correct and not refs
    else:
        terms = item.get("expected_terms", [])
        correct = bool(terms) and all(normalize(term) in normalize(answer) for term in terms) and not ABSTAIN.search(answer)
        evidence = " ".join(str(src.get("text","")) for src in sources if isinstance(src,dict) and str(src.get("ref")) in {str(n) for n in refs})
        traceable = correct and valid_refs and all(normalize(t) in normalize(evidence) for t in terms)
    if response.get("error"):
        correct = traceable = False
    return {
        "id": item["id"], "error": response.get("error"),
        "must_abstain": bool(item.get("must_abstain")),
        "correct": bool(correct),
        "citation_traceability": bool(traceable),
        "abstention_correct": (bool(correct) if item.get("must_abstain") else not bool(ABSTAIN.search(answer))),
        "citation_refs": sorted(refs),
        "source_count": len(sources),
        "latency_ms": round(float(response.get("latency_ms", 0)), 2),
        "response_sha256": hashlib.sha256(json.dumps(response, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16],
    }


def summarize(rows: list[dict]) -> dict:
    answerable = [row for row in rows if not row["must_abstain"]]
    abstainable = [row for row in rows if row["must_abstain"]]
    n = len(rows)
    return {
        "n": n, "errors": sum(bool(row["error"]) for row in rows),
        "accuracy": round(sum(row["correct"] for row in rows) / n, 4),
        "citation_traceability": round(sum(row["citation_traceability"] for row in answerable) / max(1, len(answerable)), 4),
        "abstention_correctness": round(sum(row["correct"] for row in abstainable) / max(1, len(abstainable)), 4),
        "latency_ms": {
            "mean": round(statistics.mean(row["latency_ms"] for row in rows), 2),
            "p95": round(sorted(row["latency_ms"] for row in rows)[max(0, math.ceil(0.95 * n) - 1)], 2),
        },
        "answered_rows": len(answerable),
        "abstention_rows": len(abstainable),
        "per_question": rows,
    }


def call_service(base: str, uid: str, scope: str, question: str, mode: str, token: str, timeout: float) -> dict:
    url = f"{base.rstrip('/')}/users/{uid}/scopes/{scope}/ask"
    body = json.dumps({"question": question, "mode": mode}, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        return {"answer": "", "sources": [], "latency_ms": (time.perf_counter() - started) * 1000, "error": type(error).__name__}
    result["latency_ms"] = (time.perf_counter() - started) * 1000
    return result


def self_test(questions: list[dict]) -> dict:
    """Exercise scoring with a synthetic in-memory transport; never label it model output."""
    rows = []
    for item in questions:
        if item["must_abstain"]:
            response = {"answer": "依据不足，无法确认。", "sources": [], "latency_ms": 1.0}
        else:
            response = {"answer": " ".join(item["expected_terms"]) + " [1]", "sources": [{"ref": 1, "document": "synthetic", "location": "p1", "text": " ".join(item["expected_terms"])}], "latency_ms": 1.0}
        rows.append(score_one(item, response))
    return {"kind": "self-test-only", "summary": summarize(rows)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", type=Path, default=ROOT / "questions30.json")
    parser.add_argument("--base-url")
    parser.add_argument("--uid", default="demo")
    parser.add_argument("--scope", default="personal")
    parser.add_argument("--modes", default="rag,graphrag", help="rag,graphrag; graphrag maps to the hybrid mode")
    parser.add_argument("--model", help="Deployment model identifier (operator supplied)")
    parser.add_argument("--token-env", default="CAMPUS_AI_TOKEN")
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    questions = load_questions(args.questions)
    if args.self_test:
        result = self_test(questions)
    else:
        if not args.base_url:
            raise SystemExit("provide --base-url for a real run, or --self-test for scoring validation")
        token = os.environ.get(args.token_env, "")
        url = urlsplit(args.base_url)
        if not token or not args.model or not url.hostname or url.username or url.password or url.query or url.fragment or (url.scheme != "https" and not (url.scheme=="http" and url.hostname in {"127.0.0.1","localhost","::1"})):
            parser.error("require token, --model and trusted HTTPS or loopback service")
        if not all(re.fullmatch(r"[A-Za-z0-9_-]{1,48}",v) for v in (args.uid,args.scope)):
            parser.error("invalid synthetic test scope")
        results = {}
        for label in [item.strip() for item in args.modes.split(",") if item.strip()]:
            if label not in {"rag", "graphrag"}:
                raise SystemExit("mode must be rag or graphrag")
            mode = "rag" if label == "rag" else "hybrid"
            rows = []
            for item in questions:
                response = call_service(args.base_url, args.uid, args.scope, item["question"], mode, token, args.timeout)
                rows.append(score_one(item, response))
            results[label] = summarize(rows)
        result = {"kind": "live-service-run", "model_reported_by_operator": args.model, "utc": datetime.now(timezone.utc).isoformat(), "dataset_sha256": hashlib.sha256(args.questions.read_bytes()).hexdigest(), "modes": {"rag":"rag","graphrag":"hybrid"}, "results": results}
    if args.output:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(any(x["errors"] for x in result.get("results",{}).values()))


if __name__ == "__main__":
    sys.exit(main())
