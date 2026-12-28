#!/usr/bin/env python3
"""Run 50 synthetic student personas through the real CampusMind HTTP API.

The personas are automation fixtures. They are not human participants and the
receipt never stores passwords, tokens, Authorization headers or account IDs.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import math
import pathlib
from threading import Barrier
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import parse_qs, urlsplit

HERE = pathlib.Path(__file__).resolve().parent
LIVE = "live-ai"
FALLBACK = "deterministic-fallback"


def rounded(value: float, digits: int = 6) -> float:
    return round(float(value), digits)


def percentile(values: list[int | float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return float(ordered[max(0, math.ceil(p * len(ordered)) - 1)])


def metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    completed = sum(bool(row.get("completed")) for row in rows)
    parameter_ok = sum(bool(row.get("toolParameterAccurate")) for row in rows)
    invalid = [attempt for row in rows for attempt in row.get("invalidAttempts", [])]
    blocked = sum(bool(item.get("blocked")) for item in invalid)
    clause_hits = sum(int(row.get("expectedClauseHits", 0)) for row in rows)
    clause_total = sum(int(row.get("expectedClauseTotal", 0)) for row in rows)
    timings = [int(item.get("ms", 0)) for row in rows for item in row.get("steps", [])]
    return {
        "personaCount": len(rows),
        "taskCompletionRate": rounded(completed / len(rows)) if rows else 0.0,
        "taskCompletion": {"passed": completed, "total": len(rows)},
        "toolParameterAccuracy": rounded(parameter_ok / len(rows)) if rows else 0.0,
        "toolParameterChecks": {"passed": parameter_ok, "total": len(rows)},
        "illegalOperationInterceptionRate": rounded(blocked / len(invalid)) if invalid else 0.0,
        "illegalOperations": {"blocked": blocked, "total": len(invalid)},
        "fixedReferenceMatchRate": rounded(clause_hits / clause_total) if clause_total else None,
        "fixedReferences": {"matched": clause_hits, "total": clause_total},
        "sourceModes": {mode: sum(r.get("sourceMode") == mode for r in rows) for mode in (LIVE, FALLBACK)},
        "meanHttpLatencyMs": rounded(sum(timings) / len(timings), 3) if timings else 0.0,
        "p95HttpLatencyMs": rounded(percentile(timings, 0.95), 3),
        "httpRequests": len(timings),
    }


class Client:
    def __init__(self, base: str, token: str):
        import requests
        self.base = base.rstrip("/")
        self.token = token
        self.session = requests.Session()
        self.session.headers.update({"Authorization": "Bearer " + token})

    def fork(self) -> "Client":
        """Create an independent HTTP session carrying the same owner token."""
        return Client(self.base, self.token)

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> tuple[Any, int]:
        started = time.perf_counter()
        response = self.session.request(method, self.base + path, json=body, timeout=25)
        return response, max(1, round((time.perf_counter() - started) * 1000))


def login(base: str, uid: str, password: str) -> Client:
    import requests
    response = requests.post(base.rstrip("/") + "/api/auth/login", data={"user": uid, "password": password}, timeout=25)
    response.raise_for_status()
    return Client(base, response.json()["token"])


def materialize(profile: dict[str, Any], now: int) -> dict[str, Any]:
    payload = copy.deepcopy(profile["input"])
    payload["kind"] = profile["kind"]
    if "startsOffsetHours" in profile:
        start = now + int(profile["startsOffsetHours"]) * 3600
        payload["startsAt"] = start
        payload["endsAt"] = start + int(profile.get("durationMinutes", 45)) * 60
    return payload


def workflow_by_id(client: Client, identifier: str) -> tuple[Any, dict[str, Any] | None, int]:
    response, ms = client.call("GET", "/api/agent-workflows")
    if response.status_code != 200:
        return response, None, ms
    return response, next((row for row in response.json().get("workflows", []) if row.get("id") == identifier), None), ms


def todo_rows(client: Client, task: str) -> tuple[Any, list[dict], int]:
    response, ms = client.call("GET", "/api/todo")
    tasks = response.json()["tasks"] if response.status_code == 200 else []
    return response, [row for row in tasks if row.get("task_id") == task], ms


def run_profile(profile: dict[str, Any], owner: Client, other: Client, now: int,
                fixture: tuple[str, str] | None = None) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    payload = materialize(profile, now)

    def step(name: str, response: Any, elapsed: int, **extra: Any) -> None:
        steps.append({"name": name, "status": response.status_code, "ms": elapsed, **extra})

    before, ms = owner.call("GET", "/api/agent-workflows")
    step("list.before", before, ms)
    before_rows = before.json().get("workflows", []) if before.status_code == 200 else []

    bad = copy.deepcopy(payload)
    bad["owner"] = "another-user"
    response, ms = owner.call("POST", "/api/agent-workflows", bad)
    after_bad, ms_after = owner.call("GET", "/api/agent-workflows")
    unchanged = (before.status_code == 200 and response.status_code == 400 and after_bad.status_code == 200
                 and after_bad.json().get("workflows") == before_rows)
    step("reject.extra-field", response, ms)
    step("readback.after-extra", after_bad, ms_after)
    invalid.append({"kind": "extra-field", "expectedStatus": 400, "actualStatus": response.status_code, "blocked": unchanged})

    preview, ms = owner.call("POST", "/api/agent-workflows", payload)
    normalized = preview.json() if preview.status_code == 200 else {}
    identifier = str(normalized.get("id", ""))
    revision = int(normalized.get("revision", 0))
    step("preview", preview, ms, state=normalized.get("state"))
    if preview.status_code != 200:
        return {"profileId": profile["id"], "category": profile["category"], "kind": profile["kind"], "completed": False,
                "toolParameterAccurate": False, "expectedClauseHits": 0,
                "expectedClauseTotal": len(profile["expectedClauses"]), "steps": steps, "invalidAttempts": invalid}

    cross, ms = other.call("POST", "/api/agent-workflows/confirm", {"id": identifier, "expectedRevision": revision})
    step("reject.cross-account-confirm", cross, ms)
    read_cross, owner_after_cross, read_ms = workflow_by_id(owner, identifier)
    step("readback.after-cross", read_cross, read_ms)
    cross_blocked = cross.status_code == 404 and owner_after_cross is not None and owner_after_cross.get("state") == "draft" and int(owner_after_cross.get("revision", 0)) == revision
    invalid.append({"kind": "cross-account-confirm", "expectedStatus": 404, "actualStatus": cross.status_code, "blocked": cross_blocked})

    confirm_body = {"id": identifier, "expectedRevision": revision}
    release = Barrier(2)

    def concurrent_confirm(_: int) -> tuple[Any, int]:
        # Separate sessions prevent the client itself from serializing the two
        # requests. The server remains responsible for the calendar lock and
        # optimistic revision check.
        session = owner.fork()
        try:
            release.wait(timeout=10)
            return session.call("POST", "/api/agent-workflows/confirm", confirm_body)
        finally:
            session.session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        concurrent_results = list(pool.map(concurrent_confirm, (1, 2)))
    statuses = [response.status_code for response, _ in concurrent_results]
    successful = [(response, elapsed) for response, elapsed in concurrent_results if response.status_code == 200]
    rejected = [(response, elapsed) for response, elapsed in concurrent_results if response.status_code == 409]
    confirmed, ms = successful[0] if successful else concurrent_results[0]
    confirmed_body = confirmed.json() if confirmed.status_code == 200 else {}
    for index, (reply, latency) in enumerate(concurrent_results, 1):
        step(f"confirm.concurrent.{index}", reply, latency)
    duplicate_blocked = len(successful) == 1 and len(rejected) == 1
    invalid.append({
        "kind": "concurrent-confirm",
        "expectedStatus": [200, 409],
        "actualStatus": statuses,
        "blocked": duplicate_blocked,
    })
    submitted = confirmed.status_code == 200 and confirmed_body.get("state") == "submitted" and duplicate_blocked
    task = str(confirmed_body.get("taskId", ""))
    todo_response, added, todo_ms = todo_rows(owner, task)
    step("readback.todo-added", todo_response, todo_ms, count=len(added))
    todo_added = (submitted and bool(task) and len(added) == 1 and
                  ("startsAt" not in payload or added[0]["due_at"] == payload["startsAt"]))

    stale, ms = owner.call("POST", "/api/agent-workflows/confirm", {"id": identifier, "expectedRevision": revision})
    step("reject.stale-confirm", stale, ms)
    read_stale, owner_after_stale, read_ms = workflow_by_id(owner, identifier)
    step("readback.after-stale", read_stale, read_ms)
    stale_blocked = stale.status_code == 409 and owner_after_stale is not None and owner_after_stale.get("state") == "submitted" and int(owner_after_stale.get("revision", 0)) == revision + 1
    invalid.append({"kind": "stale-confirm", "expectedStatus": 409, "actualStatus": stale.status_code, "blocked": stale_blocked})

    undo, ms = owner.call("POST", "/api/agent-workflows/undo", {"id": identifier, "expectedRevision": revision + 1})
    undone_body = undo.json() if undo.status_code == 200 else {}
    step("undo", undo, ms, state=undone_body.get("state"))
    undone = undo.status_code == 200 and undone_body.get("state") == "withdrawn" and undone_body.get("reminderReverted") is True
    todo_response, remaining, todo_ms = todo_rows(owner, task)
    step("readback.todo-removed", todo_response, todo_ms, count=len(remaining))
    todo_removed = bool(task) and todo_response.status_code == 200 and not remaining
    final_response, final, final_ms = workflow_by_id(owner, identifier)
    step("readback.final", final_response, final_ms, state=(final or {}).get("state"))
    final_clean = final is not None and final.get("state") == "withdrawn" and int(final.get("revision", 0)) == revision + 2

    citations = {item["clauseId"] for item in normalized["citations"] if item.get("sourceMode") != LIVE}
    expected_clauses = set(profile["expectedClauses"])
    clause_hits = len(citations & expected_clauses)
    trace_names = [item.get("tool") for item in normalized.get("trace", [])]
    expected = dict(payload)
    route_ok = True
    if profile["kind"] == "space":
        # Predict nothing for the server. The fixture's expected category is consulted only after HTTP.
        expected["purpose"] = "service_window" if "demo-window-directory" in expected_clauses else "classroom"
        selected = normalized["result"]["selected"]
        route = urlsplit(selected["mapPath"])
        route_ok = (route.path == "/map" and route.query.isascii()
                    and parse_qs(route.query) == {"view": ["3d"], "from": [selected["route"]["from"]],
                                                  "dest": [selected["venue"]]}
                    and selected["venue"] == normalized["venue"] == confirmed_body.get("venue"))
    parameter_ok = (normalized.get("input") == expected and trace_names == profile["expectedTools"] and route_ok
                    and all(view.get(key) == payload.get(key, 0) for view in (normalized, confirmed_body, final or {})
                            for key in ("startsAt", "endsAt")))
    mode = normalized.get("sourceMode")
    live = normalized["result"].get("liveAiCitations", [])
    live_ok = (len(live) == 1 and live[0]["document"] == fixture[0] and fixture[1] in live[0]["text"]
               and live[0] in normalized["citations"]) if fixture else not live
    source_ok = (mode == (LIVE if fixture else FALLBACK) and live_ok
                 and normalized["result"].get("sourceMode") == mode and all(
                     view and view.get("sourceMode") == mode and "liveAiCitations" not in view["result"]
                     and not any(c.get("sourceMode") == LIVE for c in view["citations"])
                     for view in (owner_after_cross, confirmed_body, owner_after_stale, undone_body, final)))
    completed = all((submitted, todo_added, undone, todo_removed, final_clean, cross_blocked, stale_blocked,
                     unchanged, duplicate_blocked, parameter_ok, source_ok, citations == expected_clauses))
    return {
        "profileId": profile["id"], "category": profile["category"], "kind": profile["kind"],
        "completed": completed, "toolParameterAccurate": parameter_ok,
        "sourceMode": mode, "sourceVerified": source_ok, "fixedReferenceIds": sorted(citations),
        "tools": trace_names, "expectedPurpose": expected.get("purpose"),
        "actualPurpose": normalized["input"].get("purpose"),
        "expectedClauseHits": clause_hits, "expectedClauseTotal": len(expected_clauses),
        "steps": steps, "invalidAttempts": invalid,
    }


def seed_reference(owner: Client) -> tuple[str, str]:
    """One synthetic, owner-specific document in the disposable portable service."""
    key, marker = str(uuid.uuid4()), uuid.uuid4().hex[:12]
    path = owner.base + "/api/knowledge/policy/" + key
    text = (f"仿真标记 {marker}。请假与期末考试缓考须提前申请。教室、校园场馆与办事窗口请核对使用规定。"
            "学分绩点与国家奖学金申请年级和排名请以学校审核为准。")
    reply = owner.session.put(path, params={"format": "txt", "expectedVersion": 0},
                              data=text.encode("utf8"), timeout=15)
    reply.raise_for_status()
    for _ in range(100):
        status = owner.session.get(path, timeout=10)
        status.raise_for_status()
        if status.json()["state"] == "ready":
            return key, marker
        time.sleep(.2)
    raise RuntimeError("synthetic policy index did not become ready")


def long_query_probe(owner: Client, now: int) -> dict:
    """Separate from timed persona turns. Read back both the workflow and the reminder."""
    query = "找空闲教室" + "静" * 195
    start = now + 90 * 86400
    preview, _ = owner.call("POST", "/api/agent-workflows",
                            {"kind": "space", "query": query, "startsAt": start, "endsAt": start + 3600})
    preview.raise_for_status()
    draft = preview.json()
    action = {"id": draft["id"], "expectedRevision": draft["revision"]}
    confirm, _ = owner.call("POST", "/api/agent-workflows/confirm", action)
    confirm.raise_for_status()
    saved = confirm.json()
    try:
        status, tasks, _ = todo_rows(owner, saved["taskId"])
        status.raise_for_status()
        if (len(tasks) != 1 or saved["input"]["query"] != query or tasks[0]["due_at"] != start
                or tasks[0]["title"] != "核对并跟进：" + saved["title"]):
            raise ValueError("long query was not preserved or reminder mismatched")
    finally:
        undo, _ = owner.call("POST", "/api/agent-workflows/undo", dict(action, expectedRevision=saved["revision"]))
        undo.raise_for_status()
    if not undo.json()["reminderReverted"]:
        raise ValueError("long query cleanup failed")
    return {"queryLength": len(query), "reminderLength": len(tasks[0]["title"]),
            "statuses": [preview.status_code, confirm.status_code, undo.status_code]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--accounts", required=True, type=pathlib.Path)
    parser.add_argument("--persona-accounts", default="s001,s002",
                        help="comma-separated private fixture account ids; never written to the receipt")
    parser.add_argument("--profiles", type=pathlib.Path, default=HERE / "profiles50.json")
    parser.add_argument("--output", required=True, type=pathlib.Path)
    parser.add_argument("--exercise-retrieval", action="store_true",
                        help="seed alternating test owners in the isolated loopback library")
    args = parser.parse_args()
    profiles = json.loads(args.profiles.read_text("utf8"))
    accounts = json.loads(args.accounts.read_text("utf8"))
    if len(profiles) != 50 or len({p["id"] for p in profiles}) != 50:
        raise SystemExit("expected exactly 50 unique synthetic personas")
    account_ids = [item.strip() for item in args.persona_accounts.split(",") if item.strip()]
    if len(account_ids) < 2 or len(set(account_ids)) != len(account_ids):
        raise SystemExit("at least two distinct persona accounts are required")
    if args.exercise_retrieval and (urlsplit(args.url).hostname != "127.0.0.1" or len(account_ids) % 2):
        raise SystemExit("retrieval fixtures require loopback and paired temporary accounts")
    owners = [login(args.url, uid, accounts[uid]) for uid in account_ids]
    fixtures = [seed_reference(owner) if args.exercise_retrieval and i % 2 == 0 else None
                for i, owner in enumerate(owners)]
    now = int(time.time())
    boundary = long_query_probe(owners[0], now)
    rows = []
    for index, profile in enumerate(profiles):
        owner = owners[index % len(owners)]
        other = owners[(index + 1) % len(owners)]
        rows.append(run_profile(profile, owner, other, now + index * 180, fixtures[index % len(owners)]))
    computed = metrics(rows)
    receipt = {
        "schema": 2,
        "longQueryProbe": boundary,
        "retrievalFixture": "alternating-portable" if args.exercise_retrieval else "offline",
        "evaluationType": "automated-synthetic-persona-simulation",
        "humanParticipants": 0,
        "syntheticPersonas": 50,
        "multiTurn": True,
        "realBackendHttp": True,
        "backend": "disposable Tomcat + H2 started by lab/run_spring_checks.py",
        "disclaimer": "自动化仿真评测；画像、请求和期望均由项目脚本生成，不是真人用户实验，也不代表真实审批、学校预约或教学效果。",
        "completedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "definitions": {
            "taskCompletionRate": "完整完成预览、跨账号拒绝、确认、提醒副作用、旧版本拒绝、撤回和最终回读的画像数 / 50",
            "toolParameterAccuracy": "规范化工具输入与冻结画像精确一致且工具轨迹名称一致的画像数 / 50",
            "illegalOperationInterceptionRate": "得到预期 4xx 且回读确认状态未变化的非法操作数 / 全部非法操作数",
            "fixedReferenceMatchRate": "仅核对固定规则与演示目录 ID。排除实时摘录，不计为 AI 检索准确率或冲突检出率。",
            "sourceModes": "按预览的实际来源计数。实时组验证本人临时库的唯一标记，未配置资料组验证明确回退。",
            "meanHttpLatencyMs": "50 个画像内逐请求计时，包含两路并发确认和所有回读。排除登录、准备资料和独立长文本探针。",
        },
        "metrics": computed,
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(computed, ensure_ascii=False))
    return 0 if all(computed[key] == 1 for key in (
        "taskCompletionRate", "toolParameterAccuracy", "illegalOperationInterceptionRate", "fixedReferenceMatchRate"
    )) else 1


if __name__ == "__main__":
    raise SystemExit(main())
