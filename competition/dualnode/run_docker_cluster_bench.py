#!/usr/bin/env python3
"""Run a real Docker/MySQL cluster benchmark without fabricating a receipt.

The runner deliberately refuses to turn a missing Docker daemon, missing
credentials, or an unconfirmed MySQL replica into performance numbers.  In
that case it writes ``status=pending_external`` and exits successfully unless
``--require-measured`` is supplied.

Credentials are read only at runtime from a local JSON file.  They are never
written to the receipt, stdout, command line, or a log file.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COMPOSE = ROOT / "compose.yaml"
DEFAULT_OUT = ROOT / "competition" / "dualnode" / "docker-cluster-receipt.json"
REQUIRED_SERVICES = {
    "gateway", "frontend", "web1", "web2", "primary", "replica", "redis", "mq", "ai-service"
}
READ_ROUTES = ("/api/board", "/api/state", "/api/agent-workflows/daily-briefing")
WRITE_MODE_CHOICES = ("none", "preview", "confirm-undo")
SECRET_KEY_RE = re.compile(r"(?:password|token|secret|authorization|api[_-]?key|credential)", re.I)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def short_commit() -> str | None:
    try:
        value = subprocess.check_output(
            ["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        return value or None
    except (OSError, subprocess.CalledProcessError):
        return None


def host_memory_bytes() -> int | None:
    try:
        import psutil
        return int(psutil.virtual_memory().total)
    except (ImportError, AttributeError, OSError):
        return None


def nearest_percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    values = sorted(values)
    index = max(0, min(len(values) - 1, math.ceil(len(values) * percentile / 100.0) - 1))
    return round(values[index], 3)


def latency_summary(samples: list[dict[str, Any]]) -> dict[str, float | int | None]:
    values = [float(row["latencyMs"]) for row in samples if row.get("latencyMs") is not None]
    return {
        "samples": len(samples),
        "p50Ms": nearest_percentile(values, 50),
        "p95Ms": nearest_percentile(values, 95),
        "p99Ms": nearest_percentile(values, 99),
        "meanMs": round(sum(values) / len(values), 3) if values else None,
    }


def load_accounts(path: Path) -> list[dict[str, str]]:
    """Load a runtime-only credential fixture and normalize it.

    Accepted shapes are ``{"user": "password"}``,
    ``{"accounts": [{"user": "...", "password": "..."}]}``, and a plain
    list of those objects.  The values are kept in memory only.
    """
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("accounts"), (list, dict)):
        raw = raw["accounts"]
    if isinstance(raw, dict):
        rows = [{"user": str(user), "password": str(password)} for user, password in raw.items()]
    elif isinstance(raw, list):
        rows = []
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("accounts must contain objects")
            user = item.get("user", item.get("username"))
            password = item.get("password", item.get("pass"))
            if user is None or password is None:
                raise ValueError("each account needs user and password")
            rows.append({"user": str(user), "password": str(password)})
    else:
        raise ValueError("accounts JSON must be an object or list")
    if not rows or len(rows) > 100:
        raise ValueError("accounts must contain 1..100 entries")
    users = [row["user"] for row in rows]
    if any(not user or len(user) > 128 or not password for user, password in ((r["user"], r["password"]) for r in rows)):
        raise ValueError("account fields are empty or too long")
    if len(set(users)) != len(users):
        raise ValueError("duplicate account user")
    return rows


def run_command(command: list[str], *, timeout: float = 30, input_text: str | None = None) -> tuple[int, str, str]:
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            input=input_text,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        return result.returncode, result.stdout, result.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, "", str(exc)


def compose_prefix(compose_file: Path, env_file: Path | None) -> list[str]:
    command = ["docker", "compose"]
    if env_file:
        command += ["--env-file", str(env_file)]
    return command + ["-f", str(compose_file)]


def parse_ps_output(raw: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                rows.append(value)
            elif isinstance(value, list):
                rows.extend(item for item in value if isinstance(item, dict))
        except json.JSONDecodeError:
            continue
    return rows


def docker_preflight(compose_file: Path, env_file: Path | None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "dockerAvailable": shutil.which("docker") is not None,
        "dockerVersion": None,
        "composeConfigOk": False,
        "observedServices": [],
        "requiredServicesPresent": False,
    }
    if not result["dockerAvailable"]:
        return result
    code, stdout, _ = run_command(["docker", "version", "--format", "{{.Server.Version}}"], timeout=30)
    if code == 0 and stdout.strip():
        result["dockerVersion"] = stdout.strip().splitlines()[-1]
    prefix = compose_prefix(compose_file, env_file)
    code, _, _ = run_command(prefix + ["config", "--quiet"], timeout=60)
    result["composeConfigOk"] = code == 0
    if not result["composeConfigOk"]:
        return result
    code, stdout, _ = run_command(prefix + ["ps", "--format", "json"], timeout=30)
    if code != 0:
        return result
    services = set()
    for row in parse_ps_output(stdout):
        service = row.get("Service") or row.get("service")
        if service:
            services.add(str(service))
    result["observedServices"] = sorted(services)
    result["requiredServicesPresent"] = REQUIRED_SERVICES.issubset(services)
    return result


def parse_primary_state(raw: str) -> dict[str, Any]:
    fields = raw.strip().splitlines()[-1].split("\t") if raw.strip() else []
    read_only = fields[0] == "1" if fields else None
    super_read_only = fields[1] == "1" if len(fields) > 1 else None
    return {
        "readOnly": read_only,
        "superReadOnly": super_read_only,
        "healthy": read_only is False and super_read_only is False,
    }


def parse_replica_state(raw: str) -> dict[str, Any]:
    fields: dict[str, str] = {}
    for line in raw.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip()
    io_running = fields.get("Replica_IO_Running", fields.get("Slave_IO_Running"))
    sql_running = fields.get("Replica_SQL_Running", fields.get("Slave_SQL_Running"))
    lag_value = fields.get("Seconds_Behind_Source", fields.get("Seconds_Behind_Master"))
    try:
        lag = int(lag_value) if lag_value not in (None, "NULL", "") else None
    except ValueError:
        lag = None
    return {
        "ioRunning": io_running,
        "sqlRunning": sql_running,
        "secondsBehind": lag,
        "healthy": io_running == "Yes" and sql_running == "Yes" and lag is not None,
    }


def mysql_replication(compose_file: Path, env_file: Path | None) -> dict[str, Any]:
    prefix = compose_prefix(compose_file, env_file)
    primary_sql = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -N -B -e "SELECT @@global.read_only,@@global.super_read_only"'
    replica_read_only_sql = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -N -B -e "SELECT @@global.read_only"'
    replica_sql = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -e "SHOW REPLICA STATUS\\G"'
    code, stdout, _ = run_command(prefix + ["exec", "-T", "primary", "sh", "-lc", primary_sql], timeout=30)
    primary = parse_primary_state(stdout) if code == 0 else {"healthy": False, "error": "primary query failed"}
    code, stdout, _ = run_command(prefix + ["exec", "-T", "replica", "sh", "-lc", replica_read_only_sql], timeout=30)
    replica_read_only = stdout.strip().splitlines()[-1] == "1" if code == 0 and stdout.strip() else None
    code, stdout, _ = run_command(prefix + ["exec", "-T", "replica", "sh", "-lc", replica_sql], timeout=30)
    replica = parse_replica_state(stdout) if code == 0 else {"healthy": False, "error": "replica query failed"}
    replica["readOnly"] = replica_read_only
    replica["healthy"] = bool(replica.get("healthy") and replica_read_only is True)
    return {
        "engine": "mysql",
        "primary": primary,
        "replica": replica,
        "replicationConfirmed": bool(primary.get("healthy") and replica.get("healthy")),
    }


def parse_cpu(value: str) -> float | None:
    try:
        return float(value.strip().rstrip("%"))
    except (AttributeError, ValueError):
        return None


def parse_memory_bytes(value: str) -> int | None:
    match = re.match(r"^\s*([0-9.]+)\s*([kmgt]?i?b)\s*$", value, re.I)
    if not match:
        return None
    number = float(match.group(1))
    unit = match.group(2).lower().replace("ib", "b")
    scale = {"b": 1, "kb": 1024, "mb": 1024**2, "gb": 1024**3, "tb": 1024**4}.get(unit)
    return int(number * scale) if scale else None


def docker_stats_snapshot(prefix: list[str]) -> list[dict[str, Any]]:
    code, stdout, _ = run_command(prefix + ["stats", "--no-stream", "--format", "{{json .}}"], timeout=30)
    if code != 0:
        return []
    result = []
    for row in parse_ps_output(stdout):
        result.append({
            "name": str(row.get("Name", "")),
            "cpuPercent": parse_cpu(str(row.get("CPUPerc", ""))),
            "memoryBytes": parse_memory_bytes(str(row.get("MemUsage", "")).split("/", 1)[0]),
            "memoryPercent": parse_cpu(str(row.get("MemPerc", ""))),
        })
    return result


class StatsSampler:
    def __init__(self, prefix: list[str], interval: float = 0.5):
        self.prefix = prefix
        self.interval = interval
        self.samples: list[dict[str, Any]] = []
        self._stop = False
        self._thread = None

    def _run(self) -> None:
        while not self._stop:
            self.samples.extend(docker_stats_snapshot(self.prefix))
            time.sleep(self.interval)

    def __enter__(self) -> "StatsSampler":
        import threading
        self._thread = threading.Thread(target=self._run, name="campus-docker-stats", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop = True
        if self._thread:
            self._thread.join(timeout=5)
        self.samples.extend(docker_stats_snapshot(self.prefix))

    def summary(self) -> dict[str, Any]:
        by_name: dict[str, dict[str, Any]] = {}
        for row in self.samples:
            name = row["name"]
            if not name:
                continue
            item = by_name.setdefault(name, {"samples": 0, "cpuPercentPeak": None, "memoryBytesPeak": None, "memoryPercentPeak": None})
            item["samples"] += 1
            for source, target in (("cpuPercent", "cpuPercentPeak"), ("memoryBytes", "memoryBytesPeak"), ("memoryPercent", "memoryPercentPeak")):
                value = row.get(source)
                if value is not None and (item[target] is None or value > item[target]):
                    item[target] = value
        return {"samples": len(self.samples), "containers": by_name}


def request_json(base_url: str, path: str, token: str | None = None, *, method: str = "GET", body: dict[str, Any] | None = None, timeout: float = 15) -> dict[str, Any]:
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    request = urllib.request.Request(base_url.rstrip("/") + path, data=payload, method=method)
    request.add_header("Accept", "application/json")
    if body is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", "Bearer " + token)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(2 * 1024 * 1024)
            status = response.status
            headers = dict(response.headers.items())
    except urllib.error.HTTPError as error:
        raw = error.read(2 * 1024 * 1024)
        status = error.code
        headers = dict(error.headers.items()) if error.headers else {}
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return {"status": 0, "latencyMs": round((time.perf_counter() - start) * 1000, 3), "error": type(error).__name__}
    try:
        decoded: Any = json.loads(raw.decode("utf-8")) if raw else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        decoded = None
    return {
        "status": int(status),
        "latencyMs": round((time.perf_counter() - start) * 1000, 3),
        "body": decoded,
        "retryAfter": headers.get("Retry-After"),
    }


def request_form(base_url: str, path: str, fields: dict[str, str], *, timeout: float = 15) -> dict[str, Any]:
    """Send a form-encoded request for the legacy login contract.

    The Java authentication endpoint reads ``HttpServletRequest`` parameters,
    so a JSON body would leave ``user`` and ``password`` empty and turn a real
    account check into a misleading 401.  Credentials remain in memory and
    are never included in the returned sample or receipt.
    """
    payload = urllib.parse.urlencode(fields).encode("utf-8")
    request = urllib.request.Request(base_url.rstrip("/") + path, data=payload, method="POST")
    request.add_header("Accept", "application/json")
    request.add_header("Content-Type", "application/x-www-form-urlencoded")
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(2 * 1024 * 1024)
            status = response.status
            headers = dict(response.headers.items())
    except urllib.error.HTTPError as error:
        raw = error.read(2 * 1024 * 1024)
        status = error.code
        headers = dict(error.headers.items()) if error.headers else {}
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return {"status": 0, "latencyMs": round((time.perf_counter() - start) * 1000, 3), "error": type(error).__name__}
    try:
        decoded: Any = json.loads(raw.decode("utf-8")) if raw else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        decoded = None
    return {
        "status": int(status),
        "latencyMs": round((time.perf_counter() - start) * 1000, 3),
        "body": decoded,
        "retryAfter": headers.get("Retry-After"),
    }


def status_counts(samples: list[dict[str, Any]]) -> dict[str, int]:
    return dict(sorted(Counter(str(row.get("status", 0)) for row in samples).items(), key=lambda item: item[0]))


def status_distribution(samples: list[dict[str, Any]]) -> dict[str, int]:
    counts = Counter(int(row.get("status", 0)) for row in samples)
    return {
        "200": counts.get(200, 0),
        "409": counts.get(409, 0),
        "429": counts.get(429, 0),
        "5xx": sum(value for code, value in counts.items() if 500 <= code <= 599),
        "other": sum(value for code, value in counts.items() if code not in {200, 409, 429} and not 500 <= code <= 599),
    }


def route_summary(samples: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "statusCounts": status_counts(samples),
        "statusDistribution": status_distribution(samples),
        "latency": latency_summary(samples),
        "totalRequests": len(samples),
    }


def authenticated_sessions(base_url: str, accounts: list[dict[str, str]]) -> tuple[dict[str, str], dict[str, Any]]:
    tokens: dict[str, str] = {}
    roles: Counter[str] = Counter()
    failures = 0
    for account in accounts:
        result = request_form(base_url, "/api/auth/login", account)
        body = result.get("body") or {}
        token = body.get("token") if isinstance(body, dict) else None
        if result.get("status") == 200 and isinstance(token, str) and token:
            tokens[account["user"]] = token
            role = body.get("role")
            if isinstance(role, str):
                roles[role] += 1
        else:
            failures += 1
    return tokens, {
        "attempted": len(accounts),
        "authenticated": len(tokens),
        "failed": failures,
        "roles": dict(roles),
        "studentAccounts": roles.get("student", 0),
    }


def measure_reads(base_url: str, tokens: dict[str, str], concurrency: int, requests_per_route: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    users = list(tokens)
    jobs = [(route, users[index % len(users)]) for route in READ_ROUTES for index in range(requests_per_route)]
    samples: list[dict[str, Any]] = []

    def one(job: tuple[str, str]) -> dict[str, Any]:
        route, user = job
        result = request_json(base_url, route, tokens[user])
        result.update({"route": route})
        return result

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(one, job) for job in jobs]
        for future in as_completed(futures):
            samples.append(future.result())
    routes = {route: route_summary([row for row in samples if row["route"] == route]) for route in READ_ROUTES}
    return {"totalRequests": len(samples), "statusCounts": status_counts(samples), "latency": latency_summary(samples), "routes": routes}, samples


def measure_write(base_url: str, user: str, token: str, mode: str) -> list[dict[str, Any]]:
    if mode == "none":
        return []
    now = int(time.time())
    body = {"kind": "todo", "title": "Docker cluster benchmark dry-run", "startsAt": now + 3600, "endsAt": now + 7200}
    preview = request_json(base_url, "/api/agent-workflows", token, method="POST", body=body)
    samples = [{"route": "POST /api/agent-workflows", **preview}]
    if mode == "preview" or preview.get("status") != 200:
        return samples
    workflow = preview.get("body") or {}
    identifier = workflow.get("id") if isinstance(workflow, dict) else None
    revision = workflow.get("revision") if isinstance(workflow, dict) else None
    if not isinstance(identifier, str) or not isinstance(revision, int):
        return samples
    confirm = request_json(base_url, "/api/agent-workflows/confirm", token, method="POST", body={"id": identifier, "expectedRevision": revision})
    samples.append({"route": "POST /api/agent-workflows/confirm", **confirm})
    if confirm.get("status") == 200:
        confirmed = confirm.get("body") or {}
        next_revision = confirmed.get("revision") if isinstance(confirmed, dict) else None
        if not isinstance(next_revision, int):
            next_revision = revision + 1
        undo = request_json(base_url, "/api/agent-workflows/undo", token, method="POST", body={"id": identifier, "expectedRevision": next_revision})
        samples.append({"route": "POST /api/agent-workflows/undo", **undo})
    return samples


def summarize_writes(samples: list[dict[str, Any]]) -> dict[str, Any]:
    routes = sorted({row["route"] for row in samples})
    return {
        "totalRequests": len(samples),
        "statusCounts": status_counts(samples),
        "latency": latency_summary(samples),
        "routes": {route: route_summary([row for row in samples if row["route"] == route]) for route in routes},
    }


def safe_error(reason: str) -> dict[str, str]:
    return {"code": reason}


def build_pending(preflight: dict[str, Any], database: dict[str, Any] | None, errors: list[dict[str, str]], args: argparse.Namespace) -> dict[str, Any]:
    return {
        "schemaVersion": 1,
        "kind": "docker-cluster-live-benchmark",
        "generatedAtUtc": utc_now(),
        "status": "pending_external",
        "statusReason": "; ".join(error["code"] for error in errors) or "external Docker cluster has not been measured",
        "sourceCommit": short_commit(),
        "topology": {
            "composeFile": "compose.yaml",
            "requiredServices": sorted(REQUIRED_SERVICES),
            "observedServices": preflight.get("observedServices", []),
            "dockerAvailable": preflight.get("dockerAvailable", False),
            "composeConfigOk": preflight.get("composeConfigOk", False),
            "requiredServicesPresent": preflight.get("requiredServicesPresent", False),
            "host": {"os": platform.system(), "python": platform.python_version(), "cpuCount": os.cpu_count(), "memoryBytes": host_memory_bytes()},
        },
        "database": database or {"engine": "mysql", "replicationConfirmed": False},
        "workload": {"readRoutes": list(READ_ROUTES), "concurrency": args.concurrency, "requestsPerRoute": args.requests_per_route, "writeMode": args.write_mode},
        "metrics": None,
        "dockerStats": None,
        "errors": errors,
        "reproduction": {"requiresRuntimeCredentials": True, "credentialsPersisted": False, "realDockerOnly": True},
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    compose_file = args.compose.resolve()
    env_file = args.env_file.resolve() if args.env_file else None
    preflight = docker_preflight(compose_file, env_file)
    errors: list[dict[str, str]] = []
    if not preflight["dockerAvailable"]:
        errors.append(safe_error("docker_unavailable"))
    elif not preflight["composeConfigOk"]:
        errors.append(safe_error("compose_config_failed"))
    elif not preflight["requiredServicesPresent"]:
        errors.append(safe_error("required_services_not_running"))
    accounts_path = args.accounts_file
    if accounts_path is None:
        errors.append(safe_error("runtime_accounts_file_missing"))
        return build_pending(preflight, None, errors, args)
    try:
        accounts = load_accounts(accounts_path.resolve())
    except (OSError, ValueError, json.JSONDecodeError):
        errors.append(safe_error("runtime_accounts_file_invalid"))
        return build_pending(preflight, None, errors, args)
    if len(accounts) < 2:
        errors.append(safe_error("at_least_two_runtime_accounts_required"))
    if errors:
        return build_pending(preflight, None, errors, args)
    database = mysql_replication(compose_file, env_file)
    if not database.get("replicationConfirmed"):
        errors.append(safe_error("mysql_replication_not_confirmed"))
    if errors:
        return build_pending(preflight, database, errors, args)
    tokens, auth = authenticated_sessions(args.base_url, accounts)
    if len(tokens) < 2:
        errors.append(safe_error("fewer_than_two_accounts_authenticated"))
    if auth.get("studentAccounts", 0) < 2:
        errors.append(safe_error("fewer_than_two_student_accounts_authenticated"))
    if errors:
        return build_pending(preflight, database, errors, args)
    prefix = compose_prefix(compose_file, env_file)
    with StatsSampler(prefix) as stats:
        reads, _ = measure_reads(args.base_url, tokens, args.concurrency, args.requests_per_route)
        write_samples: list[dict[str, Any]] = []
        if args.write_mode != "none":
            users = list(tokens)
            for index in range(min(args.write_requests, len(users))):
                write_samples.extend(measure_write(args.base_url, users[index], tokens[users[index]], args.write_mode))
    writes = summarize_writes(write_samples)
    quality_errors = []
    if reads["statusCounts"].get("500", 0) or reads["statusCounts"].get("502", 0) or reads["statusCounts"].get("503", 0):
        quality_errors.append("read_5xx_seen")
    if writes["statusCounts"].get("500", 0) or writes["statusCounts"].get("502", 0) or writes["statusCounts"].get("503", 0):
        quality_errors.append("write_5xx_seen")
    return {
        "schemaVersion": 1,
        "kind": "docker-cluster-live-benchmark",
        "generatedAtUtc": utc_now(),
        "status": "measured",
        "statusReason": "real Docker request run completed",
        "sourceCommit": short_commit(),
        "topology": {
            "composeFile": "compose.yaml",
            "requiredServices": sorted(REQUIRED_SERVICES),
            "observedServices": preflight["observedServices"],
            "dockerAvailable": True,
            "dockerVersion": preflight.get("dockerVersion"),
            "composeConfigOk": True,
            "requiredServicesPresent": True,
            "host": {"os": platform.system(), "python": platform.python_version(), "cpuCount": os.cpu_count(), "memoryBytes": host_memory_bytes()},
        },
        "database": database,
        "authentication": {
            "accountsAttempted": auth["attempted"],
            "accountsAuthenticated": auth["authenticated"],
            "studentAccounts": auth["studentAccounts"],
            "roles": auth["roles"],
            "credentialsPersisted": False,
        },
        "workload": {"readRoutes": list(READ_ROUTES), "concurrency": args.concurrency, "requestsPerRoute": args.requests_per_route, "writeMode": args.write_mode, "writeRequests": len(write_samples)},
        "metrics": {"reads": reads, "writes": writes},
        "dockerStats": stats.summary(),
        "qualityGate": {"passed": not quality_errors, "errors": quality_errors},
        "errors": [],
        "reproduction": {"requiresRuntimeCredentials": True, "credentialsPersisted": False, "realDockerOnly": True},
    }


def write_receipt(path: Path, receipt: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.environ.get("CAMPUS_GATEWAY_URL", "http://127.0.0.1:18880"))
    parser.add_argument("--compose", type=Path, default=DEFAULT_COMPOSE)
    parser.add_argument("--env-file", type=Path, default=Path(os.environ["CAMPUS_ENV"]) if os.environ.get("CAMPUS_ENV") else None)
    parser.add_argument("--accounts-file", type=Path, default=Path(os.environ["CAMPUS_BENCH_CREDENTIALS"]) if os.environ.get("CAMPUS_BENCH_CREDENTIALS") else None)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--requests-per-route", type=int, default=20)
    parser.add_argument("--write-requests", type=int, default=1)
    parser.add_argument("--write-mode", choices=WRITE_MODE_CHOICES, default="confirm-undo")
    parser.add_argument("--require-measured", action="store_true", help="return non-zero unless a real Docker/MySQL run completes")
    args = parser.parse_args(argv)
    if args.concurrency < 1 or args.concurrency > 256 or args.requests_per_route < 1 or args.requests_per_route > 10000:
        parser.error("concurrency and requests-per-route are out of bounds")
    if args.write_requests < 0 or args.write_requests > 100:
        parser.error("write-requests is out of bounds")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    receipt = run(args)
    write_receipt(args.out, receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    if args.require_measured and receipt.get("status") != "measured":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
