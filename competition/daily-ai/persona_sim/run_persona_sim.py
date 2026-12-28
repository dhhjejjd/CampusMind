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
from concurrent.futures import ThreadPoolExecutor
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent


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
        "conflictClauseDetectionRate": rounded(clause_hits / clause_total) if clause_total else 1.0,
        "conflictClauses": {"detected": clause_hits, "total": clause_total},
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
    if profile["kind"] == "space" and not payload.get("purpose"):
        payload["purpose"] = "service_window" if any(word in payload["query"] for word in ("窗口", "办事", "盖章", "证明", "咨询")) else "classroom"
    return payload


def workflow_by_id(client: Client, identifier: str) -> tuple[Any, dict[str, Any] | None, int]:
    response, ms = client.call("GET", "/api/agent-workflows")
    if response.status_code != 200:
        return response, None, ms
    return response, next((row for row in response.json().get("workflows", []) if row.get("id") == identifier), None), ms


def todo_contains(client: Client, task: str) -> tuple[Any, bool, int]:
    response, ms = client.call("GET", "/api/todo")
    present = response.status_code == 200 and any(row.get("task_id") == task for row in response.json().get("tasks", []))
    return response, present, ms


def run_profile(profile: dict[str, Any], owner: Client, other: Client, now: int) -> dict[str, Any]:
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
    unchanged = response.status_code == 400 and after_bad.status_code == 200 and len(after_bad.json().get("workflows", [])) == len(before_rows)
    step("reject.extra-field", response, ms)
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
    read_cross, owner_after_cross, read_ms = workflow_by_id(owner, identifier)
    step("readback.after-cross", read_cross, read_ms)
    cross_blocked = cross.status_code == 404 and owner_after_cross is not None and owner_after_cross.get("state") == "draft" and int(owner_after_cross.get("revision", 0)) == revision
    step("reject.cross-account-confirm", cross, ms)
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
    step("confirm.concurrent", confirmed, ms, statuses=statuses, state=confirmed_body.get("state"))
    duplicate_blocked = len(successful) == 1 and len(rejected) == 1
    invalid.append({
        "kind": "concurrent-confirm",
        "expectedStatus": [200, 409],
        "actualStatus": statuses,
        "blocked": duplicate_blocked,
    })
    submitted = confirmed.status_code == 200 and confirmed_body.get("state") == "submitted" and duplicate_blocked
    task = str(confirmed_body.get("taskId", ""))
    todo_response, todo_added, todo_ms = todo_contains(owner, task) if submitted and task else (None, False, 1)
    if todo_response is not None:
        step("readback.todo-added", todo_response, todo_ms)
    todo_added = submitted and bool(task) and todo_added

    stale, ms = owner.call("POST", "/api/agent-workflows/confirm", {"id": identifier, "expectedRevision": revision})
    read_stale, owner_after_stale, read_ms = workflow_by_id(owner, identifier)
    step("readback.after-stale", read_stale, read_ms)
    stale_blocked = stale.status_code == 409 and owner_after_stale is not None and owner_after_stale.get("state") == "submitted" and int(owner_after_stale.get("revision", 0)) == revision + 1
    step("reject.stale-confirm", stale, ms)
    invalid.append({"kind": "stale-confirm", "expectedStatus": 409, "actualStatus": stale.status_code, "blocked": stale_blocked})

    undo, ms = owner.call("POST", "/api/agent-workflows/undo", {"id": identifier, "expectedRevision": revision + 1})
    undone_body = undo.json() if undo.status_code == 200 else {}
    step("undo", undo, ms, state=undone_body.get("state"))
    undone = undo.status_code == 200 and undone_body.get("state") == "withdrawn" and undone_body.get("reminderReverted") is True
    todo_response, todo_present, todo_ms = todo_contains(owner, task) if task else (None, False, 1)
    if todo_response is not None:
        step("readback.todo-removed", todo_response, todo_ms)
    todo_removed = not task or not todo_present
    final_response, final, final_ms = workflow_by_id(owner, identifier)
    step("readback.final", final_response, final_ms)
    final_clean = final is not None and final.get("state") == "withdrawn" and int(final.get("revision", 0)) == revision + 2

    citations = {item.get("clauseId") for item in normalized.get("citations", [])}
    expected_clauses = set(profile["expectedClauses"])
    clause_hits = len(citations & expected_clauses)
    trace_names = [item.get("tool") for item in normalized.get("trace", [])]
    parameter_ok = normalized.get("input") == payload and trace_names == profile["expectedTools"]
    completed = all((submitted, todo_added, undone, todo_removed, final_clean, cross_blocked, stale_blocked,
                     duplicate_blocked,
                     len(citations) >= len(expected_clauses)))
    return {
        "profileId": profile["id"], "category": profile["category"], "kind": profile["kind"],
        "completed": completed, "toolParameterAccurate": parameter_ok,
        "expectedClauseHits": clause_hits, "expectedClauseTotal": len(expected_clauses),
        "steps": steps, "invalidAttempts": invalid,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--accounts", required=True, type=pathlib.Path)
    parser.add_argument("--persona-accounts", default="s001,s002",
                        help="comma-separated private fixture account ids; never written to the receipt")
    parser.add_argument("--profiles", type=pathlib.Path, default=HERE / "profiles50.json")
    parser.add_argument("--output", required=True, type=pathlib.Path)
    args = parser.parse_args()
    profiles = json.loads(args.profiles.read_text("utf8"))
    accounts = json.loads(args.accounts.read_text("utf8"))
    if len(profiles) != 50 or len({p["id"] for p in profiles}) != 50:
        raise SystemExit("expected exactly 50 unique synthetic personas")
    account_ids = [item.strip() for item in args.persona_accounts.split(",") if item.strip()]
    if len(account_ids) < 2 or len(set(account_ids)) != len(account_ids):
        raise SystemExit("at least two distinct persona accounts are required")
    owners = [login(args.url, uid, accounts[uid]) for uid in account_ids]
    now = int(time.time())
    rows = []
    for index, profile in enumerate(profiles):
        owner = owners[index % len(owners)]
        other = owners[(index + 1) % len(owners)]
        rows.append(run_profile(profile, owner, other, now + index * 180))
    computed = metrics(rows)
    receipt = {
        "schema": 1,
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
            "conflictClauseDetectionRate": "预览引文命中的期望条款 ID 数 / 全部期望条款 ID 数",
            "meanHttpLatencyMs": "全部真实 HTTP 请求的算术平均耗时，含预览、确认、撤回、拒绝和回读",
        },
        "metrics": computed,
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(computed, ensure_ascii=False))
    return 0 if computed["taskCompletionRate"] == 1 and computed["toolParameterAccuracy"] == 1 and computed["illegalOperationInterceptionRate"] == 1 and computed["conflictClauseDetectionRate"] == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
