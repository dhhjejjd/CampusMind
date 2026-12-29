"""Replay anonymous failover samples offline. The digest detects drift, not provenance."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

DEFAULT_RECEIPT = Path(__file__).with_name("docker-failover-receipt.json")
PENDING = {"status": "pending_external", "metrics": None}
ROUTES = ("/api/board", "/api/state")
NODES = ("web1", "web2")
# Swap the route order every pair to avoid phase locking with round-robin Nginx.
SCHEDULE = ROUTES + ROUTES[::-1]
MARKS = ("stopUs", "stoppedUs", "startUs", "healthyUs", "endUs")
INTERVAL_US = 250_000
HOLD_US = 3_000_000
TIMER_TOLERANCE_US = 10_000


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(evidence):
    return hashlib.sha256(canonical(evidence)).hexdigest()


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON field")
    return result


def fields(obj, *names):
    require(type(obj) is dict and set(obj) == set(names), "missing or unexpected fields")


def integer(x, minimum=0):
    return type(x) is int and minimum <= x < 2**63


def healthy(snapshot, stopped=False):
    """Both web servers inherit a healthcheck. Nginx additionally needs live HTTP evidence."""
    if type(snapshot) is not dict or set(snapshot) != {"gateway", *NODES}:
        return False
    for name, row in snapshot.items():
        if type(row) is not dict or set(row) != {"state", "health"}:
            return False
        if stopped and name == "web2":
            # The last probe can be stale after exit. Only an explicit exit proves shutdown.
            if row["state"] != "exited" or row["health"] not in ("", "starting", "healthy", "unhealthy"):
                return False
        elif row["state"] != "running" or row["health"] not in (
                ("", "healthy") if name == "gateway" else ("healthy",)):
            return False
    return True


def success(row):
    return row["status"] == 200 and row["bodyValid"] and row["node"] in NODES


def covered(rows, nodes=NODES):
    seen = {(r["route"], r["node"]) for r in rows if success(r)}
    return all((path, node) in seen for path in ROUTES for node in nodes)


def phase(rows):
    require(rows, "empty traffic window")

    def counts(group):
        require(group, "missing route")
        return {"totalRequests": len(group), "invalidOrFailed": sum(not success(r) for r in group),
                "statusCounts": dict(Counter(str(r["status"]) for r in group)),
                "maxLatencyMs": max(r["latencyUs"] for r in group) / 1000,
                "valid200ByNode": dict(Counter(r["node"] for r in group if success(r)))}

    return {**counts(rows), "routes": {p: counts([r for r in rows if r["route"] == p]) for p in ROUTES}}


def replay(evidence):
    fields(evidence, "before", "stopped", "restored", "clock", "samples")
    require(healthy(evidence["before"]) and healthy(evidence["stopped"], True)
            and healthy(evidence["restored"]), "inconsistent container state")
    clock = evidence["clock"]
    fields(clock, *MARKS)
    times = [clock[k] for k in MARKS]
    require(all(integer(t, 1) for t in times) and all(a < b for a, b in zip(times, times[1:])),
            "invalid monotonic clock")
    stop, down, start, ready, end = times
    require(start - down >= HOLD_US - TIMER_TOLERANCE_US, "shortened web2 outage")
    rows = evidence["samples"]
    require(type(rows) is list and rows, "missing samples")
    last = 0
    for i, r in enumerate(rows):
        fields(r, "seq", "route", "startUs", "latencyUs", "status", "node", "bodyValid")
        require(integer(r["seq"]) and r["seq"] == i and r["route"] == SCHEDULE[i % len(SCHEDULE)],
                "missing or reordered sample")
        require(integer(r["latencyUs"], 1) and integer(r["startUs"]) and last <= r["startUs"] < end
                and r["startUs"] - last <= 2_000_000, "gap or overlap in HTTP sampling")
        require(i == 0 or r["startUs"] - last >= INTERVAL_US - TIMER_TOLERANCE_US,
                "impossible sampling interval")
        last = r["startUs"] + r["latencyUs"]
        require(integer(r["status"]) and (r["status"] == 0 or 100 <= r["status"] <= 599),
                "invalid HTTP status")
        require(r["node"] in (*NODES, None) and type(r["bodyValid"]) is bool, "invalid sample")
        require(not r["bodyValid"] or r["status"] == 200, "invalid success flag")
        require(r["status"] or r["node"] is None, "transport error with node")
    require(last <= end <= last + 2_000_000, "incomplete final sample")
    warm = [r for r in rows if r["startUs"] + r["latencyUs"] <= stop]
    switch = [r for r in rows if stop <= r["startUs"] < start]
    stable = [r for r in switch if down <= r["startUs"] and r["startUs"] + r["latencyUs"] <= start]
    restored = [r for r in rows if r["startUs"] >= ready]
    require(covered(warm) and covered(restored), "both routes must reach both nodes before and after")
    require(covered(stable, ("web1",)) and not any(r["node"] == "web2" for r in stable),
            "missing web1-only interval")
    # Recovery is observed on completed valid responses, not container health alone.
    first = {}
    for r in rows:
        if r["startUs"] >= start and success(r):
            first.setdefault((r["route"], r["node"]), r["startUs"] + r["latencyUs"] - start)
    return {"all": phase(rows), "duringStop": phase(switch), "web2Down": phase(stable),
            "afterRestore": phase(restored), "stopToExitMs": (down - stop) / 1000,
            "startToHealthyMs": (ready - start) / 1000,
            "firstWeb2Ms": min(first[p, "web2"] for p in ROUTES) / 1000,
            "recoveryMs": max(first.values()) / 1000}


def verify_receipt(path: Path):
    doc = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if doc == PENDING:
        return doc
    fields(doc, "status", "schema", "evidence", "sha256", "metrics")
    require(doc["status"] == "measured" and doc["schema"] == "campus-docker-failover-v1", "unknown receipt")
    require(doc["sha256"] == digest(doc["evidence"]), "evidence digest mismatch")
    require(canonical(doc["metrics"]) == canonical(replay(doc["evidence"])), "summary differs from replay")
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, nargs="?", default=DEFAULT_RECEIPT)
    parser.add_argument("--require-measured", action="store_true")
    args = parser.parse_args()
    try:
        receipt = verify_receipt(args.receipt)
        if args.require_measured:
            require(receipt["status"] == "measured", "Docker evidence pending")
    except (OSError, ValueError, RecursionError) as exc:
        raise SystemExit(f"FAIL docker failover: {exc}") from exc
    print(f"DOCKER_FAILOVER_RECEIPT_OK status={receipt['status']}")
    print(f"DOCKER_FAILOVER_MEASURED={int(receipt['status'] == 'measured')}")


if __name__ == "__main__":
    main()
