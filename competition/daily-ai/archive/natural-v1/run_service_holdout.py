#!/usr/bin/env python3
"""Run natural-policy holdout through the real ai-service HTTP pipeline.

The runner uploads all six frozen documents to a fresh scope, waits for the
service indexer, then sends exactly one request per question and arm. ``rag``
uses the service's lexical/dense retrieval, while ``hybrid`` enables the
service GraphRAG path. The service is responsible for ``knowledge.retrieve``
and citation verification. The script never sends question-level source filters.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAMESPACE = uuid.UUID("3fca2bb9-2c5c-4437-bb70-2b1c75d35fb7")
ABSTAIN_RE = re.compile(r"无法|没有找到|没有可引用|依据不足|证据不足|不能确认|未找到|未提供|不知道")


def fail(message: str) -> None:
    raise SystemExit("SERVICE_HOLDOUT_FAILED: " + message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def url_base(value: str) -> str:
    parsed = urllib.parse.urlsplit(value)
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        fail("base URL must not contain credentials, query or fragment")
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    ):
        fail("base URL must be HTTPS or loopback HTTP")
    return value.rstrip("/")


def frozen() -> tuple[dict, list[dict]]:
    freeze = json.loads((ROOT / "freeze.json").read_text(encoding="utf-8"))
    questions = json.loads((ROOT / "questions40.json").read_text(encoding="utf-8"))["questions"]
    if len(questions) != 40:
        fail("question count")
    if sha((ROOT / "questions40.json").read_bytes()) != freeze["questionsSha256"]:
        fail("question hash")
    for name, expected in freeze["corpus"].items():
        if sha((ROOT / "corpus" / name).read_bytes()) != expected:
            fail("corpus hash " + name)
    return freeze, questions


def request_json(url: str, token: str, method: str = "GET", payload: dict | None = None, body: bytes | None = None) -> dict | list:
    headers = {"Accept": "application/json", "Authorization": "Bearer " + token}
    data = body
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def documents(base: str, uid: str, scope: str, token: str) -> list[dict]:
    url = f"{base}/users/{urllib.parse.quote(uid)}/documents"
    result = request_json(url, token)
    if not isinstance(result, list):
        fail("documents response is not a list")
    return [row for row in result if isinstance(row, dict) and row.get("scope") == scope]


def upload_all(base: str, uid: str, scope: str, token: str, freeze: dict) -> list[dict]:
    if documents(base, uid, scope, token):
        fail("run scope is not empty")
    uploaded = []
    for name in sorted(freeze["corpus"]):
        doc_id = str(uuid.uuid5(NAMESPACE, freeze["datasetId"] + ":" + name))
        body = (ROOT / "corpus" / name).read_bytes()
        url = (
            f"{base}/users/{urllib.parse.quote(uid)}/scopes/{urllib.parse.quote(scope)}"
            f"/documents/{doc_id}?format=md&name={urllib.parse.quote(name)}"
        )
        reply = request_json(url, token, method="PUT", body=body)
        if not isinstance(reply, dict):
            fail("upload response")
        uploaded.append({"name": name, "documentId": doc_id, "sha256": sha(body)})
    deadline = time.monotonic() + 1800
    pending = {item["documentId"]: item for item in uploaded}
    while pending and time.monotonic() < deadline:
        for doc_id, item in list(pending.items()):
            url = f"{base}/users/{urllib.parse.quote(uid)}/scopes/{urllib.parse.quote(scope)}/documents/{doc_id}"
            state = request_json(url, token)
            if not isinstance(state, dict):
                fail("document status response")
            if state.get("state") == "ready":
                item["version"] = state.get("version")
                pending.pop(doc_id)
            elif state.get("state") == "failed":
                fail("document indexing failed: " + item["name"])
        if pending:
            time.sleep(2)
    if pending:
        fail("document indexing timeout")
    return uploaded


def ask(base: str, uid: str, scope: str, token: str, question: str, mode: str) -> tuple[dict, float]:
    url = f"{base}/users/{urllib.parse.quote(uid)}/scopes/{urllib.parse.quote(scope)}/ask"
    started = time.perf_counter()
    try:
        response = request_json(url, token, method="POST", payload={"question": question, "mode": mode})
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as error:
        response = {"answer": "", "sources": [], "error": type(error).__name__}
    if not isinstance(response, dict):
        response = {"answer": "", "sources": [], "error": "invalid_response"}
    return response, round((time.perf_counter() - started) * 1000, 2)


def lexical(item: dict, response: dict) -> tuple[bool, bool, bool, list[str]]:
    answer = str(response.get("answer", ""))
    sources = response.get("sources") if isinstance(response.get("sources"), list) else []
    refs = re.findall(r"\[(\d+)\]", answer)
    cited = [str(source.get("chunk")) for source in sources if isinstance(source, dict) and str(source.get("ref", "")).isdigit() and str(source.get("ref")) in refs]
    if item["type"] == "must_abstain":
        return bool(ABSTAIN_RE.search(answer)) and not refs, False, bool(response.get("error")), cited
    normalized = answer.replace(" ", "").lower()
    facts = all(any(str(value).replace(" ", "").lower() in normalized for value in group) for group in item["requiredFactGroups"])
    return facts and not bool(ABSTAIN_RE.search(answer)), bool(cited), bool(response.get("error")), cited


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--uid", required=True)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--token-env", default="CAMPUS_HOLDOUT_TOKEN")
    parser.add_argument("--pace-seconds", type=float, default=2.1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", args.uid) or not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", args.scope):
        fail("uid and scope must be safe identifiers")
    if args.output.exists() or Path(str(args.output) + ".partial.jsonl").exists():
        fail("output already exists")
    base = url_base(args.base_url)
    token = os.environ.get(args.token_env, "").strip()
    if not token:
        fail("missing token environment variable")
    freeze, questions = frozen()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    uploaded = upload_all(base, args.uid, args.scope, token, freeze)
    rows = []
    partial = Path(str(args.output) + ".partial.jsonl")
    with partial.open("x", encoding="utf-8", newline="\n") as journal:
        for i, item in enumerate(questions):
            arms = (("rag", "rag"), ("graph", "hybrid")) if i % 2 == 0 else (("graph", "hybrid"), ("rag", "rag"))
            for arm, mode in arms:
                response, ms = ask(base, args.uid, args.scope, token, item["question"], mode)
                screened, citation, error, selected = lexical(item, response)
                row = {
                    "id": item["id"], "category": item["category"], "arm": arm,
                    "serviceMode": mode, "status": 200 if not error else 599,
                    "model": args.model, "selected": selected, "answer": str(response.get("answer", "")),
                    "abstained": item["type"] == "must_abstain" and screened, "cited": citation,
                    "expectedCheck": screened and (not citation or item["type"] == "answerable"),
                    "ms": ms, "promptTokens": int(response.get("usage", {}).get("prompt_tokens", 0)),
                    "outputTokens": int(response.get("usage", {}).get("completion_tokens", 0)),
                    "sequence": len(rows) + 1,
                }
                if error:
                    row["error"] = "service request failed"
                rows.append(row)
                journal.write(json.dumps(row, ensure_ascii=False) + "\n")
                journal.flush()
                if args.pace_seconds:
                    time.sleep(args.pace_seconds)
    input_tokens = sum(row["promptTokens"] for row in rows)
    output_tokens = sum(row["outputTokens"] for row in rows)
    ordered = sorted(row["ms"] for row in rows)
    result = {
        "schemaVersion": 1, "datasetId": freeze["datasetId"], "protocol": "zero-tuning-one-shot",
        "executionMode": "service-backed ai-service HTTP upload/index/ask",
        "frozenCommit": freeze["frozenCommit"], "startedAt": utc(), "completedAt": utc(),
        "modelRequested": args.model, "modelProvider": "operator-declared service deployment",
        "endpointHost": urllib.parse.urlsplit(base).hostname, "remoteSourceRevisionAttested": False,
        "retrieval": {"candidateDocuments": sorted(freeze["corpus"]), "oracleFiltering": False,
                      "questionSourceIdsUsed": False, "graphImplementation": "ai-service knowledge.retrieve(mode=hybrid) -> graph_rag.search",
                      "answerVerifier": "ai-service/knowledge.py verify_answer"},
        "service": {"baseUrl": base, "uid": args.uid, "scope": args.scope, "uploaded": uploaded,
                    "requestModes": {"rag": "rag", "graph": "hybrid"}},
        "usage": {"calls": len(rows), "inputTokens": input_tokens, "outputTokens": output_tokens,
                  "p95AnswerMs": ordered[max(0, math.ceil(.95 * len(ordered)) - 1)] if ordered else 0,
                  "estimatedCostCny": None, "costNote": "service response did not attest token pricing"},
        "rows": rows,
    }
    with args.output.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    partial.unlink()
    print(json.dumps({"status": "SERVICE_RUN_COMPLETE", "calls": len(rows), "output": str(args.output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit("Archived service adapter. Use competition/daily-ai/holdout/run_holdout.py with new materials.")
