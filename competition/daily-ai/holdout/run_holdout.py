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
import math
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

# The published questions were used before. Their scores cannot be refreshed.
PUBLISHED = {
    "365e0f70e4cdaaf0ed668453e045537f1e5e89969baf8228fa7a137d0d08ea99",
    "8ffa92371c8c238070f4a9cd91c6c374006548cdb3b7b261fe4b6f0b0134938c",
}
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
        pass_candidate = not error and facts_in_answer and not response.get("abstained") and not bool(ABSTAIN.search(answer))
        trace_candidate = not error and bool(valid_refs) and facts_in_evidence
    return {
        "status": "pending-manual-review",
        "lexicalScreenPass": bool(pass_candidate),
        "citationScreenPass": bool(trace_candidate),
        "semanticCorrect": None,
        "citationFaithful": None,
    }


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)


def _read(request, timeout, token):
    with urllib.request.build_opener(NoRedirect).open(request, timeout=timeout) as response:
        raw = response.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError("oversized service reply")
    value = json.loads(raw.decode("utf-8"))
    if token in json.dumps(value, ensure_ascii=False):
        raise ValueError("credential in service reply")
    return value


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
    value = _read(request, timeout, token)
    if not isinstance(value, dict):
        raise ValueError("service response must be a JSON object")
    return value


def list_documents(base: str, uid: str, scope: str, token: str, timeout: float) -> list[dict]:
    url = f"{base}/users/{urllib.parse.quote(uid)}/documents"
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "Authorization": "Bearer " + token}
    )
    value = _read(request, timeout, token)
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
    documents: dict[str, bytes],
    pace: float,
) -> list[dict]:
    existing = list_documents(base, uid, scope, token, timeout)
    if existing:
        raise RuntimeError("run scope is not empty; use a new scope for every frozen run")
    uploaded = []
    for name, data in sorted(documents.items()):
        digest = hashlib.sha256(data).hexdigest()
        document_id = str(uuid.uuid5(NAMESPACE, name + ":" + digest))
        query = urllib.parse.urlencode({"format": Path(name).suffix[1:], "name": name, "expectedVersion": 0})
        url = (
            f"{base}/users/{urllib.parse.quote(uid)}/scopes/{urllib.parse.quote(scope)}"
            f"/documents/{document_id}?{query}"
        )
        _request_json(url, token, method="PUT", raw_body=data, timeout=timeout)
        # Uploads share the service's write quota with /ask.
        if pace:
            time.sleep(pace)
        uploaded.append({
            "sourceId": name,
            "documentId": document_id,
            "sha256": digest,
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
                if type(status.get("version")) is not int or status["version"] != 1:
                    raise RuntimeError("unexpected document version")
                item["version"] = status["version"]
                pending.pop(document_id)
            elif state == "failed":
                raise RuntimeError(f"document indexing failed for {item['sourceId']}")
        if pending:
            time.sleep(2)
    if pending:
        raise RuntimeError("document indexing timed out: " + ", ".join(item["sourceId"] for item in pending.values()))
    check_scope(base, uid, scope, token, timeout, uploaded)
    return uploaded


def check_scope(base, uid, scope, token, timeout, uploaded):
    items = list_documents(base, uid, scope, token, timeout)
    expected = {row["documentId"]: row["version"] for row in uploaded}
    if (len(items) != len(expected) or {row.get("id") for row in items} != expected.keys()
            or any(row.get("state") != "ready" or row.get("portable") is not False
                   or type(row.get("version")) is not int or row["version"] != expected[row["id"]]
                   for row in items)):
        raise RuntimeError("scope changed or not a full-service index")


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


def checked_response(response, versions):
    """Discard foreign excerpts before writing even the partial journal."""
    rejected = {"answer": "", "sources": [], "protocolError": "unbound-service-response",
                "clientLatencyMs": response.get("clientLatencyMs")}
    if "error" in response:
        return {"error": "service-request-failed", "clientLatencyMs": response.get("clientLatencyMs")}
    if "protocolError" in response:
        return rejected
    answer, sources = response.get("answer"), response.get("sources")
    if not isinstance(answer, str) or not answer.strip() or not isinstance(sources, list) or len(sources) > 6:
        return rejected
    if any(len(ref) > 1 or ref not in "123456" for ref in CITATION.findall(answer)):
        return rejected
    refs, chunks = set(), set()
    safe = []
    for row in sources:
        if not isinstance(row, dict):
            return rejected
        doc, ref, chunk = row.get("document"), row.get("ref"), row.get("chunk")
        if (not isinstance(doc, str) or doc not in versions or type(row.get("version")) is not int
                or row["version"] != versions[doc] or type(ref) is not int or not 1 <= ref <= 6
                or ref in refs or not isinstance(chunk, str) or not chunk or chunk in chunks
                or not isinstance(row.get("text"), str) or not row["text"].strip()):
            return rejected
        refs.add(ref)
        chunks.add(chunk)
        safe.append({key: row[key] for key in ("document", "version", "ref", "chunk", "text")})
    abstained = response.get("abstained", False)
    if (type(abstained) is not bool or abstained != (not sources)
            or (abstained and response.get("evidenceChains"))
            or {int(r) for r in CITATION.findall(answer)} != refs):
        return rejected
    return {"answer": answer, "sources": safe, "abstained": abstained,
            "clientLatencyMs": response.get("clientLatencyMs")}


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


def _verified(path, digest):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("frozen bytes changed: " + path.name)
    return raw


def load_dataset(root, manifest_sha256):
    """Read the pinned natural-policy format once, before any external requests."""
    manifest = json.loads(_verified(root / "freeze.json", manifest_sha256))
    if manifest["questionsSha256"] in PUBLISHED:
        raise ValueError("published questions are offline-only")
    questions = json.loads(_verified(root / "questions40.json", manifest["questionsSha256"]))
    items = questions["questions"]
    if (manifest["schemaVersion"] != 1 or manifest["datasetId"] != questions["datasetId"]
            or not manifest["frozenAt"] or len(manifest["corpus"]) != 6 or len(items) != 40
            or len({q["id"] for q in items}) != 40 or len({q["question"].strip() for q in items}) != 40
            or Counter(q["category"] for q in items) !=
            {"single_document_fact": 15, "multi_hop": 15, "must_abstain": 10}):
        raise ValueError("expected six documents and 15/15/10 distinct questions")
    for q in items:
        refusal = q["category"] == "must_abstain"
        if (not q["id"] or not 1 <= len(q["question"].strip()) <= 1200
                or q["type"] != ("must_abstain" if refusal else "answerable")
                or not isinstance(q["requiredFactGroups"], list)
                or bool(q["requiredFactGroups"]) == refusal
                or any(not isinstance(group, list) or not group
                       or not all(isinstance(v, str) and normalize(v) for v in group)
                       for group in q["requiredFactGroups"])):
            raise ValueError("invalid question or evaluation criteria")
    # A reformat, reorder or change of labels cannot turn seen questions into new ones.
    archive = Path(__file__).resolve().parents[1] / "archive"
    for name in ("natural-v1", "public-policy-v1"):
        old = (archive / name / "questions40.json").read_bytes()
        if hashlib.sha256(old).hexdigest() not in PUBLISHED:
            raise ValueError("archived question hash changed")
        seen = {normalize(q["question"]) for q in json.loads(old)["questions"]}
        if any(normalize(q["question"]) in seen for q in items):
            raise ValueError("published questions are offline-only")
    documents = {}
    folder = (root / "corpus").resolve(strict=True)
    if folder.parent != root.resolve():
        raise ValueError("invalid corpus directory")
    for name, digest in manifest["corpus"].items():
        path = folder / name
        if (not re.fullmatch(r"[a-zA-Z0-9_-]{1,120}\.(?:md|txt)", name)
                or path.resolve(strict=True).parent != folder or path.is_symlink()):
            raise ValueError("invalid document path")
        documents[name] = _verified(path, digest)
    return dict(manifest, datasetSha256=manifest_sha256), documents, items


def run(args: argparse.Namespace) -> dict:
    return collect(args, *load_dataset(args.dataset, args.manifest_sha256))


def collect(args, manifest, documents, items):
    # The transport gets only preverified document bytes and unlabelled questions.
    questions = [(item["id"], item["question"]) for item in items]
    if len(questions) != 40 or len(documents) != 6:
        raise ValueError("incomplete corpus or question list")
    base = validate_base_url(args.base_url)
    token = os.environ.get(args.token_env, "").strip()
    if not token:
        raise ValueError(f"environment variable {args.token_env} is empty")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", args.uid):
        raise ValueError("uid must contain 1-48 letters, digits, underscore, or hyphen")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", args.scope):
        raise ValueError("scope must contain 1-48 letters, digits, underscore, or hyphen")
    modes = ["rag", "hybrid"]
    if token in args.model or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}", args.model):
        raise ValueError("invalid model label")
    output = args.output.resolve()
    if (not all(map(math.isfinite, (args.timeout, args.index_timeout, args.pace_seconds)))
            or args.timeout <= 0 or args.index_timeout <= 0 or args.pace_seconds < 0):
        raise ValueError("timeouts must be positive and pace must be non-negative")
    if output.exists() or Path(str(output) + ".partial.jsonl").exists():
        raise ValueError("output and partial journal must not already exist")
    output.parent.mkdir(parents=True, exist_ok=True)
    started_at = utc_now()
    rows: list[dict] = []
    partial = Path(str(output) + ".partial.jsonl")
    # Claim this run before the first network write, even for simultaneous clients.
    with partial.open("x", encoding="utf-8", newline="\n") as journal:
        uploaded = upload_corpus(
            base, args.uid, args.scope, token, args.timeout, args.index_timeout,
            documents, args.pace_seconds,
        )
        versions = {item["documentId"]: item["version"] for item in uploaded}
        for i, (qid, question) in enumerate(questions):
            # Keep each pair adjacent and alternate its first arm. Only the text
            # travels to /ask. Gold fields are used later for offline screening.
            offset = i % len(modes)
            for mode in modes[offset:] + modes[:offset]:
                response = ask(
                    base,
                    args.uid,
                    args.scope,
                    token,
                    question,
                    mode,
                    args.timeout,
                )
                response = checked_response(response, versions)
                row = {
                    "questionId": qid,
                    "mode": mode,
                    "response": response,
                    "responseSha256": hashlib.sha256(
                        json.dumps(response, ensure_ascii=False, sort_keys=True).encode("utf-8")
                    ).hexdigest(),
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
    check_scope(base, args.uid, args.scope, token, args.timeout, uploaded)
    gold = {item["id"]: item for item in items}
    for row in rows:
        row["screening"] = candidate_screen(gold[row["questionId"]], row["response"])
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
    parser.add_argument("--dataset", required=True, type=Path, help="fresh frozen natural-policy dataset")
    parser.add_argument("--manifest-sha256", required=True, help="precommitted freeze.json SHA-256")
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--index-timeout", type=float, default=1800)
    parser.add_argument("--pace-seconds", type=float, default=2.1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, AttributeError) as error:
        print(f"FAIL: {type(error).__name__} during frozen service evaluation", file=sys.stderr)
        return 1
    print(json.dumps({
        "status": "live-run-unreviewed",
        "output": str(args.output),
        "summary": result["summary"],
    }, ensure_ascii=False))
    return int(result["summary"]["responseErrors"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
