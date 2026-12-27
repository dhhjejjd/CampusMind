#!/usr/bin/env python3
"""Run the frozen holdout against a real CampusMind AI service.

This runner records observations and an explicitly provisional lexical screen.
It never labels an answer correct: semantic correctness and citation fidelity
remain pending until a reviewer records a verdict.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

import freeze

ROOT = Path(__file__).resolve().parent
ABSTAIN = re.compile(
    r"无法|没有找到|没有可引用|依据不足|证据不足|不能确认|未找到|未提供|不知道|无法回答"
)
CITATION = re.compile(r"\[(\d+)\]")
NAMESPACE = uuid.UUID("c3b67a37-cc28-4ee0-9ca9-c066aa61d437")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def normalize(text: object) -> str:
    value = unicodedata.normalize("NFKC", str(text or "")).lower()
    return re.sub(r"[^0-9a-z\u3400-\u9fff]+", "", value)


def validate_base_url(base_url: str) -> str:
    parsed = urllib.parse.urlsplit(base_url)
    if (
        not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or (
            parsed.scheme != "https"
            and not (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"})
        )
    ):
        raise ValueError("base URL must be trusted HTTPS or loopback HTTP without credentials")
    return base_url.rstrip("/")


def candidate_screen(item: dict, response: dict) -> dict:
    """Return a lexical screening hint; manual verdicts remain pending."""
    answer = str(response.get("answer", ""))
    sources = response.get("sources") if isinstance(response.get("sources"), list) else []
    refs = {int(value) for value in CITATION.findall(answer)}
    source_refs = {
        int(source.get("ref"))
        for source in sources
        if isinstance(source, dict) and str(source.get("ref", "")).isdigit()
    }
    valid_refs = bool(refs) and refs.issubset(source_refs)
    cited_text = " ".join(
        str(source.get("text", ""))
        for source in sources
        if isinstance(source, dict) and str(source.get("ref", "")).isdigit() and int(source["ref"]) in refs
    )
    error = response.get("error") or response.get("protocolError")
    if item["type"] == "must_abstain":
        pass_candidate = (not error and bool(ABSTAIN.search(answer)) and not refs
                          and response.get("sources") == [] and not response.get("evidenceChains"))
        trace_candidate = pass_candidate
    else:
        answer_text = normalize(answer)
        evidence_text = normalize(cited_text)
        facts_in_answer = all(
            any(normalize(alternative) in answer_text for alternative in group)
            for group in item["requiredFactGroups"]
        )
        facts_in_evidence = all(
            any(normalize(alternative) in evidence_text for alternative in group)
            for group in item["requiredFactGroups"]
        )
        pass_candidate = not error and facts_in_answer and not bool(ABSTAIN.search(answer))
        trace_candidate = not error and bool(valid_refs) and facts_in_evidence
    return {
        "status": "pending-manual-review",
        "lexicalScreenPass": bool(pass_candidate),
        "citationScreenPass": bool(trace_candidate),
        "semanticCorrect": None,
        "citationFaithful": None,
    }


def _request_json(
    url: str,
    token: str,
    *,
    method: str = "GET",
    payload: dict | None = None,
    raw_body: bytes | None = None,
    timeout: float = 120,
) -> dict:
    headers = {"Accept": "application/json", "Authorization": "Bearer " + token}
    data = raw_body
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        value = json.loads(response.read().decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("service response must be a JSON object")
    return value


def list_documents(base: str, uid: str, scope: str, token: str, timeout: float) -> list[dict]:
    url = f"{base}/users/{urllib.parse.quote(uid)}/documents"
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "Authorization": "Bearer " + token}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        value = json.loads(response.read().decode("utf-8"))
    if not isinstance(value, list):
        raise ValueError("documents response must be a JSON list")
    return [row for row in value if isinstance(row, dict) and row.get("scope") == scope]


def upload_corpus(
    base: str,
    uid: str,
    scope: str,
    token: str,
    timeout: float,
    index_timeout: float,
    manifest: dict,
    sources: list[dict],
) -> list[dict]:
    existing = list_documents(base, uid, scope, token, timeout)
    if existing:
        raise RuntimeError("run scope is not empty; use a new scope for every frozen run")
    uploaded = []
    for source in sources:
        document_id = str(uuid.uuid5(NAMESPACE, manifest["datasetSha256"] + ":" + source["id"]))
        path = (ROOT / source["redactedFile"]).read_bytes()
        query = urllib.parse.urlencode({"format": "txt", "name": source["id"] + ".txt"})
        url = (
            f"{base}/users/{urllib.parse.quote(uid)}/scopes/{urllib.parse.quote(scope)}"
            f"/documents/{document_id}?{query}"
        )
        _request_json(url, token, method="PUT", raw_body=path, timeout=timeout)
        uploaded.append({
            "sourceId": source["id"],
            "documentId": document_id,
            "sha256": hashlib.sha256(path).hexdigest(),
        })
    deadline = time.monotonic() + index_timeout
    pending = {item["documentId"]: item for item in uploaded}
    while pending and time.monotonic() < deadline:
        for document_id, item in list(pending.items()):
            url = (
                f"{base}/users/{urllib.parse.quote(uid)}/scopes/{urllib.parse.quote(scope)}"
                f"/documents/{document_id}"
            )
            status = _request_json(url, token, timeout=timeout)
            state = status.get("state")
            if state == "ready":
                item["version"] = status.get("version")
                pending.pop(document_id)
            elif state == "failed":
                raise RuntimeError(f"document indexing failed for {item['sourceId']}")
        if pending:
            time.sleep(2)
    if pending:
        raise RuntimeError("document indexing timed out: " + ", ".join(item["sourceId"] for item in pending.values()))
    return uploaded


def ask(
    base: str,
    uid: str,
    scope: str,
    token: str,
    question: str,
    mode: str,
    timeout: float,
) -> dict:
    url = (
        f"{base}/users/{urllib.parse.quote(uid)}/scopes/{urllib.parse.quote(scope)}/ask"
    )
    started = time.perf_counter()
    try:
        response = _request_json(
            url,
            token,
            method="POST",
            payload={"question": question, "mode": mode},
            timeout=timeout,
        )
    except urllib.error.HTTPError as error:
        response = {"answer": "", "sources": [], "error": f"HTTP {error.code}"}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as error:
        response = {"answer": "", "sources": [], "error": type(error).__name__}
    if "本地原文检索 · 未调用生成模型" in str(response.get("answer", "")):
        response["protocolError"] = "portable-mode-detected"
    response["clientLatencyMs"] = round((time.perf_counter() - started) * 1000, 2)
    return response


def result_payload(
    manifest: dict,
    uploaded: list[dict],
    *,
    base_url: str,
    model: str,
    modes: list[str],
    pace_seconds: float,
    started_at: str,
    completed_at: str,
    rows: list[dict],
) -> dict:
    screening_passes = sum(row["screening"]["lexicalScreenPass"] for row in rows)
    trace_passes = sum(row["screening"]["citationScreenPass"] for row in rows)
    transport_errors = sum(bool(row["response"].get("error")) for row in rows)
    protocol_errors = sum(bool(row["response"].get("protocolError")) for row in rows)
    response_errors = sum(
        bool(row["response"].get("error") or row["response"].get("protocolError"))
        for row in rows
    )
    return {
        "schemaVersion": 1,
        "kind": "live-service-run-unreviewed",
        "datasetId": manifest["datasetId"],
        "datasetSha256": manifest["datasetSha256"],
        "frozenAt": manifest["frozenAt"],
        "startedAt": started_at,
        "completedAt": completed_at,
        "service": {
            "transport": urllib.parse.urlsplit(base_url).scheme,
            "schedule": "rotating-first-arm-per-question",
            "modelReportedByOperator": model,
            "modes": modes,
            "requestPaceSeconds": pace_seconds,
            "clientScriptSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "remoteSourceRevisionAttested": False,
        },
        "corpus": uploaded,
        "rows": rows,
        "summary": {
            "plannedCalls": len(rows),
            "transportErrors": transport_errors,
            "protocolErrors": protocol_errors,
            "responseErrors": response_errors,
            "eligibleForManualAdjudication": response_errors == 0,
            "manualRowsPending": len(rows),
            "lexicalScreenPasses": screening_passes,
            "citationScreenPasses": trace_passes,
            "accuracy": None,
        },
        "evidenceBoundary": (
            "This file records what the endpoint returned. Lexical and citation screens are "
            "provisional hints only. Semantic correctness, source faithfulness, and final "
            "accuracy remain null until manual adjudication is recorded separately."
        ),
    }


def run(args: argparse.Namespace) -> dict:
    manifest = freeze.verify_frozen()
    base = validate_base_url(args.base_url)
    token = os.environ.get(args.token_env, "").strip()
    if not token:
        raise ValueError(f"environment variable {args.token_env} is empty")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", args.uid):
        raise ValueError("uid must contain 1-48 letters, digits, underscore, or hyphen")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", args.scope):
        raise ValueError("scope must contain 1-48 letters, digits, underscore, or hyphen")
    modes = [mode.strip() for mode in args.modes.split(",") if mode.strip()]
    if not modes or len(modes) != len(set(modes)) or any(mode not in {"rag", "local", "global", "hybrid"} for mode in modes):
        raise ValueError("modes must be unique values from rag,local,global,hybrid")
    output = args.output.resolve()
    if args.timeout <= 0 or args.index_timeout <= 0 or args.pace_seconds < 0:
        raise ValueError("timeouts must be positive and pace must be non-negative")
    if output.exists() or Path(str(output) + ".partial.jsonl").exists():
        raise ValueError("output and partial journal must not already exist")
    output.parent.mkdir(parents=True, exist_ok=True)
    sources_payload = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    questions_payload = json.loads((ROOT / "questions40.json").read_text(encoding="utf-8"))
    started_at = utc_now()
    rows: list[dict] = []
    partial = Path(str(output) + ".partial.jsonl")
    # Claim this run before the first network write, even for simultaneous clients.
    with partial.open("x", encoding="utf-8", newline="\n") as journal:
        uploaded = upload_corpus(
            base, args.uid, args.scope, token, args.timeout, args.index_timeout,
            manifest, sources_payload["sources"],
        )
        for i, item in enumerate(questions_payload["questions"]):
            # Keep each pair adjacent and alternate its first arm. Only the text
            # travels to /ask. Gold fields are used later for offline screening.
            offset = i % len(modes)
            for mode in modes[offset:] + modes[:offset]:
                response = ask(
                    base,
                    args.uid,
                    args.scope,
                    token,
                    item["question"],
                    mode,
                    args.timeout,
                )
                row = {
                    "questionId": item["id"],
                    "mode": mode,
                    "response": response,
                    "responseSha256": hashlib.sha256(
                        json.dumps(response, ensure_ascii=False, sort_keys=True).encode("utf-8")
                    ).hexdigest(),
                    "screening": candidate_screen(item, response),
                    "manualAdjudication": {
                        "semanticCorrect": None,
                        "citationFaithful": None,
                        "reviewer": None,
                        "reviewedAt": None,
                        "note": "",
                    },
                }
                rows.append(row)
                journal.write(json.dumps(row, ensure_ascii=False) + "\n")
                journal.flush()
                if args.pace_seconds:
                    time.sleep(args.pace_seconds)
    result = result_payload(
        manifest,
        uploaded,
        base_url=base,
        model=args.model,
        modes=modes,
        pace_seconds=args.pace_seconds,
        started_at=started_at,
        completed_at=utc_now(),
        rows=rows,
    )
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--uid", required=True)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--model", required=True, help="operator-supplied deployment model label")
    parser.add_argument("--token-env", default="CAMPUS_AI_TOKEN")
    parser.add_argument("--modes", default="hybrid")
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--index-timeout", type=float, default=1800)
    parser.add_argument("--pace-seconds", type=float, default=2.1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args)
    except (OSError, ValueError, RuntimeError, urllib.error.URLError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "status": "live-run-unreviewed",
        "output": str(args.output),
        "summary": result["summary"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
