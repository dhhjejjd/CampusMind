"""Run a local, disposable Compose experiment and record anonymous HTTP observations."""
from __future__ import annotations

import argparse
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import sys
import threading
import time
from contextlib import contextmanager

if __package__:
    from . import run_docker_cluster_bench as bench, verify_docker_failover_check as check
else:
    import run_docker_cluster_bench as bench
    import verify_docker_failover_check as check

PROJECT = "campusmind-failover"
SERVICES = ("gateway", *check.NODES)
BODY_LIMIT = 4 * 1024 * 1024


def text(value):
    return type(value) is str and bool(value.strip())


def positive(value):
    return check.integer(value, 1)


def positive_int32(value):
    return positive(value) and value < 2**31


def epoch_seconds(value):
    return check.integer(value, -(2**63))


def venue_id(value):
    # An event may have no catalog match, and history may predate the venue.
    return value is None or text(value)


# Public EventQueries.board projection. Never retain response bodies or row values.
PUBLIC_COLUMNS = {
    "events": {
        "id": positive_int32, "title": text, "place": text, "venue_id": venue_id,
        "floor_no": lambda v: v is None or positive_int32(v),
        "room_name": lambda v: v is None or type(v) is str,
        "starts": epoch_seconds, "ends": epoch_seconds, "deadline": epoch_seconds,
        "capacity": positive_int32, "revision": positive_int32, "phase": lambda v: v == "live",
        "register_at": epoch_seconds, "booked": check.integer, "arrived": check.integer,
        "waiting": check.integer, "offered": check.integer,
        "registration_state": lambda v: v in ("open", "scheduled", "closed"),
    },
    "venues": {"id": text, "name": text},
    "entries": {"venue_id": venue_id, "venue_name": text, "n": positive},
    "recent": {"place": text, "at_time": check.integer, "n": positive},
    "trend": {"bucket": lambda v: check.integer(v) and v % 300 == 0, "n": positive},
}
ROW_KEYS = {
    "events": ("id",), "venues": ("id",), "entries": ("venue_id", "venue_name"),
    "recent": ("place", "at_time"), "trend": ("bucket",),
}


def command(cmd, timeout=30):
    code, stdout, _ = bench.run_command(cmd, timeout=timeout)
    if code:
        raise RuntimeError("Docker command failed or timed out")
    return stdout.strip()


def local_daemon():
    if not shutil.which("docker"):
        raise RuntimeError("Docker CLI unavailable")
    if os.getenv("DOCKER_HOST") and not os.getenv("DOCKER_CONTEXT"):
        host = os.environ["DOCKER_HOST"]
    else:
        host = command(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"])
    if not host.startswith(("unix:///", "npipe:////./pipe/")):
        raise RuntimeError("Only a local Docker socket is permitted")
    docker = ["docker", "--host", host]
    command(docker + ["version", "--format", "{{.Server.Version}}"])
    return docker


class Stack:
    def __init__(self, env_file):
        self.docker = local_daemon()
        options = bench.compose_prefix(bench.DEFAULT_COMPOSE, env_file)[2:]
        self.compose = self.docker + ["compose", "-p", PROJECT, *options]
        command(self.compose + ["config", "--quiet"])
        binding = command(self.compose + ["port", "gateway", "80"])
        match = re.fullmatch(r"127\.0\.0\.1:([0-9]{1,5})", binding)
        if not match or not 0 < int(match[1]) < 65536:
            raise RuntimeError("Expected a loopback-only gateway")
        self.port = int(match[1])
        self.ids = {}

    def snapshot(self):
        raw = command(self.compose + ["ps", "--all", "--format", "json", *SERVICES])
        rows = json.loads(raw) if raw.startswith("[") else [json.loads(s) for s in raw.splitlines()]
        states, ids = {}, {}
        for row in rows:
            name = row["Service"]
            ident = row["ID"]
            if (name in states or name not in SERVICES or row["Project"] != PROJECT
                    or not re.fullmatch("[a-f0-9]{12,64}", ident)):
                raise RuntimeError("Ambiguous or unexpected Compose service")
            ids[name] = ident
            states[name] = {"state": row["State"], "health": row.get("Health") or ""}
        if set(ids) != set(SERVICES) or len(set(ids.values())) != 3 or (self.ids and self.ids != ids):
            raise RuntimeError("Missing or replaced Compose container")
        self.ids = ids
        return states

    def wait(self, stopped=False):
        deadline = time.monotonic() + (30 if stopped else 120)
        while True:
            state = self.snapshot()
            if check.healthy(state, stopped):
                return state
            if time.monotonic() >= deadline:
                raise RuntimeError("Container health transition not observed")
            time.sleep(0.5)

    def action(self, verb):
        # Pin the exact previously validated container even if the Compose stack is replaced.
        command(self.docker + [verb, self.ids["web2"]], timeout=60)


def valid_projection(response):
    declared = response.getheader("Content-Length")
    if declared is not None and (not re.fullmatch("[0-9]{1,10}", declared) or int(declared) > BODY_LIMIT):
        return False
    raw = response.read(BODY_LIMIT + 1)
    if len(raw) > BODY_LIMIT or (declared is not None and len(raw) != int(declared)):
        return False
    body = json.loads(raw, object_pairs_hook=check.unique_object)
    if (type(body) is not dict or set(body) != {"mode", "updated", *PUBLIC_COLUMNS}
            or body["mode"] != "分布式" or not check.integer(body["updated"], 1)):
        return False
    for name, columns in PUBLIC_COLUMNS.items():
        if not isinstance(body[name], list):
            return False
        seen = set()
        for row in body[name]:
            if (type(row) is not dict or row.keys() != columns.keys()
                    or not all(valid(row[key]) for key, valid in columns.items())):
                return False
            key = tuple(row[field] for field in ROW_KEYS[name])
            if key in seen:
                return False
            seen.add(key)
            if name == "events":
                # EventQueries.board, Workflow.validate and Workflow.occupied use the same snapshot.
                if ((row["floor_no"] is None) != (row["room_name"] is None)
                        or not row["deadline"] <= row["starts"] < row["ends"]
                        or row["arrived"] > row["booked"]
                        or row["booked"] + row["offered"] > row["capacity"]):
                    return False
    return True


def request(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    status, node, valid = 0, None, False
    try:
        conn.request("GET", path, headers={"Accept": "application/json", "Connection": "close"})
        response = conn.getresponse()
        status = response.status
        header = response.getheader("X-Node")
        node = header if header in check.NODES else None
        if status == 200:
            valid = valid_projection(response)
    except (ValueError, OSError, RecursionError, http.client.HTTPException):
        # A timeout, non-JSON or incomplete response is still an observation.
        valid = False
    finally:
        conn.close()
    return {"status": status, "node": node, "bodyValid": valid}


class Traffic:
    def __init__(self, port):
        self.port = port
        self.origin = time.monotonic_ns()
        self.rows = []
        self.halt = threading.Event()
        self.thread = threading.Thread(target=self.collect, daemon=True)

    def now(self):
        return (time.monotonic_ns() - self.origin) // 1000

    def collect(self):
        while not self.halt.is_set():
            seq = len(self.rows)
            path = check.SCHEDULE[seq % len(check.SCHEDULE)]
            begin = self.now()
            observation = request(self.port, path)
            self.rows.append({"seq": seq, "route": path, "startUs": begin,
                              "latencyUs": self.now() - begin, **observation})
            self.halt.wait(check.INTERVAL_US / 1_000_000)

    def await_routes(self, since, nodes=check.NODES, timeout=30):
        deadline = time.monotonic() + timeout
        while self.thread.is_alive() and time.monotonic() < deadline:
            if check.covered([r for r in self.rows.copy() if r["startUs"] >= since], nodes):
                return
            time.sleep(0.1)
        raise RuntimeError("Expected HTTP routes and X-Node evidence not observed")

    def finish(self):
        self.halt.set()
        self.thread.join(timeout=6)
        if self.thread.is_alive():
            raise RuntimeError("HTTP sampler did not stop")


@contextmanager
def outage(stack, clock, now, evidence):
    clock["stopUs"] = now()
    try:
        stack.action("stop")
        evidence["stopped"] = stack.wait(stopped=True)
        clock["stoppedUs"] = now()
        yield
    finally:
        # Includes failed/ambiguous stop, failed HTTP sampling, and Ctrl+C.
        clock["startUs"] = now()
        try:
            stack.action("start")
            evidence["restored"] = stack.wait()
        except Exception as exc:
            raise RuntimeError("web2 restart unconfirmed. Inspect the isolated Compose stack immediately") from exc
        clock["healthyUs"] = now()


def run(env_file):
    try:
        stack = Stack(env_file)
        before = stack.wait()
    except (RuntimeError, OSError) as exc:
        print("Docker preflight unavailable:", type(exc).__name__, file=sys.stderr)
        return check.PENDING
    clock = {}
    traffic = Traffic(stack.port)
    evidence = {"before": before, "clock": clock, "samples": traffic.rows}
    traffic.thread.start()
    try:
        # A running gateway with no HTTP healthcheck does not suffice.
        traffic.await_routes(0)
        if not check.healthy(stack.snapshot()):
            raise RuntimeError("Stack changed during preflight")
        with outage(stack, clock, traffic.now, evidence):
            time.sleep(check.HOLD_US / 1_000_000)
            traffic.await_routes(clock["stoppedUs"], ("web1",))
        traffic.await_routes(clock["healthyUs"])
        if not check.healthy(stack.snapshot()):
            raise RuntimeError("Unhealthy stack after traffic recovery")
    finally:
        traffic.finish()
    clock["endUs"] = traffic.now()
    return {"schema": "campus-docker-failover-v1", "status": "measured", "evidence": evidence,
            "sha256": check.digest(evidence), "metrics": check.replay(evidence)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--out", type=Path, default=check.DEFAULT_RECEIPT)
    parser.add_argument("--require-measured", action="store_true")
    args = parser.parse_args()
    try:
        doc = run(args.env_file.resolve() if args.env_file else None)
    except (RuntimeError, ValueError, OSError) as exc:
        raise SystemExit(f"FAIL failover check, no new measurements published: {exc}") from exc
    args.out.parent.mkdir(parents=True, exist_ok=True)
    temp = args.out.with_suffix(f".{os.getpid()}.tmp")
    try:
        temp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        check.verify_receipt(temp)
        temp.replace(args.out)
    finally:
        temp.unlink(missing_ok=True)
    print("DOCKER_FAILOVER_STATUS=" + doc["status"])
    return int(args.require_measured and doc["status"] != "measured")


if __name__ == "__main__":
    sys.exit(main())
