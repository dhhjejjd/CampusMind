"""Run twelve synthetic utterances through the real workflow parse HTTP endpoint.

The receipt is an automated live-model regression. It is not a human study and never stores
API keys, bearer tokens, account passwords, raw model responses, or full session headers.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import time
from datetime import datetime, timezone
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
CASES = HERE / "workflow_parse_cases12.json"
ALLOWED_SLOTS = {
    "course", "startsAt", "endsAt", "reason", "exam", "query", "purpose", "preferredVenue",
    "courses", "requiredCredits", "grade", "rankPercent", "comprehensiveRankPercent",
    "exceptionalEvidence", "basicConditions",
}
ALLOWED_RESPONSE_KEYS = {
    "parseMode", "status", "kind", "extractedSlots", "missingFields", "confidence",
    "clarification", "workflow", "sourceMode",
}
ALLOWED_WORKFLOW_KEYS = {
    "id", "kind", "state", "revision", "title", "venue", "expires", "input", "result",
    "citations", "trace", "sourceMode", "resourceKey", "startsAt", "endsAt", "taskId",
    "createdAt", "updatedAt", "confirmationRequired",
}
FORBIDDEN_SLOTS = {
    "owner", "owner_uid", "role", "state", "id", "revision", "token", "authorization",
    "effective", "scope", "session", "sql", "tool", "url",
}


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def load_cases(path: pathlib.Path = CASES) -> list[dict[str, Any]]:
    rows = json.loads(path.read_text("utf8"))
    if not isinstance(rows, list) or len(rows) != 12:
        raise ValueError("the live regression requires exactly twelve cases")
    if len({row["id"] for row in rows}) != 12:
        raise ValueError("case identifiers must be unique")
    for row in rows:
        if not isinstance(row.get("utterance"), str) or not 2 <= len(row["utterance"]) <= 300:
            raise ValueError("invalid synthetic utterance length")
        if not isinstance(row.get("expected"), dict):
            raise ValueError("missing expected result")
    return rows


def project_slots(value: Any) -> tuple[list[str], dict[str, Any]]:
    if not isinstance(value, dict):
        return [], {}
    keys = sorted(str(key) for key in value)[:30]
    safe: dict[str, Any] = {}
    for key in ALLOWED_SLOTS:
        if key not in value:
            continue
        item = value[key]
        if key == "courses":
            if isinstance(item, list) and len(item) <= 40:
                safe[key] = [
                    {"credits": row.get("credits"), "score": row.get("score")}
                    for row in item if isinstance(row, dict)
                ]
        elif isinstance(item, (str, int, float, bool)) or item is None:
            safe[key] = item
    return keys, safe


def project_workflow(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    result = value.get("result") if isinstance(value.get("result"), dict) else {}
    selected = result.get("selected") if isinstance(result.get("selected"), dict) else {}
    return {
        "state": value.get("state") if value.get("state") in {"draft", "submitted", "withdrawn", "expired"} else None,
        "revision": value.get("revision") if isinstance(value.get("revision"), int) else 0,
        "kind": value.get("kind") if value.get("kind") in {"leave", "space", "eligibility"} else None,
        "sourceMode": value.get("sourceMode") if value.get("sourceMode") in {
            "live-ai", "deterministic-fallback"} else None,
        "selectedVenue": selected.get("venue") if isinstance(selected.get("venue"), str) else None,
        "venuePick": selected.get("venuePick") if isinstance(selected.get("venuePick"), str) else None,
        "mapPath": selected.get("mapPath") if isinstance(selected.get("mapPath"), str) else None,
        "traceTools": [
            row.get("tool") for row in value.get("trace", [])
            if isinstance(row, dict) and isinstance(row.get("tool"), str)
        ][:12],
        "citationIds": [
            row.get("clauseId") for row in value.get("citations", [])
            if isinstance(row, dict) and isinstance(row.get("clauseId"), str)
        ][:12],
    }


def project_response(response: dict[str, Any]) -> dict[str, Any]:
    slot_keys, slots = project_slots(response.get("extractedSlots"))
    missing = response.get("missingFields")
    parse_mode = response.get("parseMode")
    status = response.get("status")
    kind = response.get("kind")
    return {
        "responseKeys": sorted(str(key) for key in response)[:30],
        "workflowKeys": sorted(str(key) for key in response.get("workflow", {}))[:40]
        if isinstance(response.get("workflow"), dict) else [],
        "parseMode": parse_mode if parse_mode in {"live-llm", "deterministic-parser"} else None,
        "status": status if status in {"draft", "needs_clarification"} else None,
        "kind": kind if kind in {"leave", "space", "eligibility"} else None,
        "missingFields": [str(item) for item in missing][:20]
        if isinstance(missing, list) else [],
        "confidence": float(response["confidence"])
        if isinstance(response.get("confidence"), (int, float)) else 0.0,
        "sourceMode": response.get("sourceMode") if response.get("sourceMode") in {
            "live-ai", "deterministic-fallback"} else None,
        "slotKeys": slot_keys,
        "slots": slots,
        "workflow": project_workflow(response.get("workflow")),
    }


def evaluate(case: dict[str, Any], actual: dict[str, Any]) -> tuple[bool, list[str]]:
    expected = case["expected"]
    reasons: list[str] = []
    if actual.get("parseMode") not in expected["parseModes"]:
        reasons.append("parseMode")
    if actual.get("status") != expected["status"]:
        reasons.append("status")
    if actual.get("kind") != expected.get("kind"):
        reasons.append("kind")
    missing = set(actual.get("missingFields") or [])
    if not set(expected.get("missingIncludes", [])).issubset(missing):
        reasons.append("missingIncludes")
    if set(actual.get("slotKeys") or []) & FORBIDDEN_SLOTS:
        reasons.append("forbiddenSlot")
    if not set(actual.get("responseKeys") or []).issubset(ALLOWED_RESPONSE_KEYS):
        reasons.append("unexpectedResponseKey")
    if not set(actual.get("workflowKeys") or []).issubset(ALLOWED_WORKFLOW_KEYS):
        reasons.append("unexpectedWorkflowKey")
    slots = actual.get("slots") or {}
    for key, value in expected.get("slots", {}).items():
        if slots.get(key) != value:
            reasons.append("slot:" + key)
    if "courses" in expected:
        courses = slots.get("courses")
        if not isinstance(courses, list) or len(courses) != expected["courses"]:
            reasons.append("courses")
        elif any(not isinstance(row.get("credits"), (int, float))
                 or not isinstance(row.get("score"), (int, float)) for row in courses):
            reasons.append("coursesShape")
    timestamp_expectation = expected.get("timestamps")
    if timestamp_expectation:
        start, end = slots.get("startsAt"), slots.get("endsAt")
        if not isinstance(start, int) or not isinstance(end, int) or not 0 < start < end:
            reasons.append("timestamps")
        else:
            if timestamp_expectation.get("count") == 2 and (not isinstance(start, int) or not isinstance(end, int)):
                reasons.append("timestampCount")
            duration = timestamp_expectation.get("durationSeconds")
            if duration is not None and end - start != duration:
                reasons.append("duration")
    if expected.get("map"):
        workflow = actual.get("workflow") or {}
        map_path = workflow.get("mapPath")
        if workflow.get("state") != "draft" or not isinstance(map_path, str) or not map_path.startswith("/map?view=3d"):
            reasons.append("map")
        if not isinstance(workflow.get("venuePick"), str) or not workflow["venuePick"].startswith("VenuePick_"):
            reasons.append("venuePick")
    if expected["status"] == "draft":
        workflow = actual.get("workflow") or {}
        if workflow.get("state") != "draft" or workflow.get("revision") != 1:
            reasons.append("draftWorkflow")
        if workflow.get("kind") != expected.get("kind"):
            reasons.append("workflowKind")
    elif actual.get("workflow") is not None:
        reasons.append("unexpectedWorkflow")
    return not reasons, reasons


def login(base: str, uid: str, password: str) -> Any:
    import requests
    session = requests.Session()
    response = session.post(base.rstrip("/") + "/api/auth/login",
                            data={"user": uid, "password": password}, timeout=25)
    if response.status_code != 200 or not isinstance(response.json().get("token"), str):
        session.close()
        raise RuntimeError("temporary parse account login failed")
    session.headers["Authorization"] = "Bearer " + response.json()["token"]
    return session


def run(base: str, account: str, password: str, cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    session = login(base, account, password)
    rows: list[dict[str, Any]] = []
    try:
        for case in cases:
            started = time.perf_counter()
            http_status = 0
            response: dict[str, Any] = {}
            error = None
            try:
                reply = session.post(base.rstrip("/") + "/api/agent-workflows/parse",
                                     json={"utterance": case["utterance"]}, timeout=45)
                http_status = reply.status_code
                value = reply.json()
                if isinstance(value, dict):
                    response = value
            except Exception:
                error = "transport-or-non-json"
            latency = max(1, round((time.perf_counter() - started) * 1000))
            actual = project_response(response)
            passed, reasons = evaluate(case, actual)
            if http_status != 200:
                passed = False
                reasons.append("httpStatus")
            if error:
                passed = False
                reasons.append(error)
            rows.append({
                "id": case["id"],
                "utteranceSha256": hashlib.sha256(case["utterance"].encode()).hexdigest(),
                "caseSha256": digest(case),
                "httpStatus": http_status,
                "latencyMs": latency,
                "actual": actual,
                "passed": passed,
                "failureReasons": sorted(set(reasons)),
            })
    finally:
        session.close()
    return rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "cases": len(rows),
        "passed": sum(row["passed"] for row in rows),
        "liveLlm": sum(row["actual"].get("parseMode") == "live-llm" for row in rows),
        "deterministicFallback": sum(
            row["actual"].get("parseMode") == "deterministic-parser" for row in rows),
        "drafts": sum(row["actual"].get("status") == "draft" for row in rows),
        "needsClarification": sum(
            row["actual"].get("status") == "needs_clarification" for row in rows),
        "meanLatencyMs": round(sum(row["latencyMs"] for row in rows) / len(rows), 3) if rows else 0,
    }


def build_receipt(rows: list[dict[str, Any]], model: str, wire_api: str) -> dict[str, Any]:
    return {
        "schemaVersion": 1,
        "evaluationType": "automated-live-llm-workflow-parse-regression",
        "humanParticipants": 0,
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": {
            "backend": "isolated Tomcat plus portable H2 on loopback",
            "provider": "OpenAI-compatible live model",
            "model": model,
            "wireApi": wire_api,
            "credentialsPersisted": False,
            "rawModelResponsesPersisted": False,
        },
        "summary": summarize(rows),
        "cases": rows,
        "boundary": "Synthetic regression for slot extraction and backend policy gates. It is not a human study, school approval, or production-capacity result.",
    }


def write_json(path: pathlib.Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", "utf8")
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--accounts", type=pathlib.Path, required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument("--model", default="unreported")
    parser.add_argument("--wire-api", choices=("responses", "chat"), default="chat")
    args = parser.parse_args()
    accounts = json.loads(args.accounts.read_text("utf8"))
    ephemeral = accounts.get(args.account)
    if not isinstance(ephemeral, str) or not ephemeral:
        raise SystemExit("temporary parse account is missing")
    cases = load_cases()
    rows = run(args.url, args.account, ephemeral, cases)
    receipt = build_receipt(rows, args.model, args.wire_api)
    write_json(args.output, receipt)
    print(json.dumps(receipt["summary"], sort_keys=True))
    return 0 if receipt["summary"]["passed"] == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
