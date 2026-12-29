#!/usr/bin/env python3
"""Offline verifier for the real Docker cluster benchmark receipt."""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RECEIPT = ROOT / "competition" / "dualnode" / "docker-cluster-receipt.json"
REQUIRED_SERVICES = {"gateway", "frontend", "web1", "web2", "primary", "replica", "redis", "mq", "ai-service"}
SECRET_KEY_RE = re.compile(r"(?:password|token|secret|authorization|api[_-]?key|credential)", re.I)
LOCAL_PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]|/(?:Users|home|tmp|private)/)")


def fail(message: str) -> None:
    raise AssertionError(message)


def walk(value: Any, path: str = "receipt"):
    yield path, value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f"{path}[{index}]")


def number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        fail(f"{name} must be a finite number")
    return float(value)


def verify_pending(receipt: dict[str, Any]) -> None:
    if receipt.get("metrics") is not None:
        fail("pending_external receipt must not contain performance metrics")
    if receipt.get("dockerStats") is not None:
        fail("pending_external receipt must not contain docker stats")
    reason = receipt.get("statusReason")
    if not isinstance(reason, str) or not reason.strip():
        fail("pending_external receipt needs a statusReason")
    database = receipt.get("database")
    if not isinstance(database, dict) or database.get("replicationConfirmed") is True:
        fail("pending_external receipt cannot claim confirmed replication")


def verify_measured(receipt: dict[str, Any]) -> None:
    topology = receipt.get("topology")
    if not isinstance(topology, dict):
        fail("missing topology")
    if topology.get("dockerAvailable") is not True or topology.get("composeConfigOk") is not True:
        fail("measured receipt requires Docker and compose config evidence")
    observed = set(topology.get("observedServices", []))
    if not REQUIRED_SERVICES.issubset(observed):
        fail("measured receipt is missing required services")
    database = receipt.get("database")
    if not isinstance(database, dict) or database.get("engine") != "mysql" or database.get("replicationConfirmed") is not True:
        fail("measured receipt requires confirmed MySQL primary/replica state")
    primary = database.get("primary")
    replica = database.get("replica")
    if not isinstance(primary, dict) or primary.get("readOnly") is not False:
        fail("measured receipt requires a writable MySQL primary")
    if not isinstance(replica, dict) or replica.get("readOnly") is not True:
        fail("measured receipt requires a read-only MySQL replica")
    auth = receipt.get("authentication")
    if not isinstance(auth, dict) or int(auth.get("accountsAuthenticated", 0)) < 2 or int(auth.get("studentAccounts", 0)) < 2:
        fail("measured receipt requires at least two authenticated student accounts")
    metrics = receipt.get("metrics")
    if not isinstance(metrics, dict):
        fail("missing metrics")
    for name in ("reads", "writes"):
        block = metrics.get(name)
        if not isinstance(block, dict):
            fail(f"missing {name} metrics")
        total = block.get("totalRequests")
        if not isinstance(total, int) or total < (1 if name == "reads" else 0):
            fail(f"invalid {name} totalRequests")
        counts = block.get("statusCounts")
        if not isinstance(counts, dict) or sum(int(v) for v in counts.values()) != total:
            fail(f"{name} statusCounts do not sum to totalRequests")
        distribution = block.get("statusDistribution")
        if not isinstance(distribution, dict) or sum(int(v) for v in distribution.values()) != total:
            fail(f"{name} statusDistribution does not sum to totalRequests")
        for key in ("200", "409", "429", "5xx"):
            if key not in distribution:
                fail(f"{name} statusDistribution is missing {key}")
        latency = block.get("latency")
        if not isinstance(latency, dict):
            fail(f"missing {name} latency summary")
        p50 = latency.get("p50Ms")
        p95 = latency.get("p95Ms")
        p99 = latency.get("p99Ms")
        if total and any(v is None for v in (p50, p95, p99)):
            fail(f"{name} latency percentiles missing")
        if total and not (number(p50, "p50") <= number(p95, "p95") <= number(p99, "p99")):
            fail(f"{name} latency percentiles are not monotone")
        routes = block.get("routes")
        if not isinstance(routes, dict):
            fail(f"missing {name} route breakdown")
    stats = receipt.get("dockerStats")
    if not isinstance(stats, dict) or int(stats.get("samples", 0)) < 1 or not stats.get("containers"):
        fail("measured receipt requires docker stats samples")
    for name, row in stats["containers"].items():
        if not isinstance(row, dict) or int(row.get("samples", 0)) < 1:
            fail(f"invalid docker stats row for {name}")
        for key in ("cpuPercentPeak", "memoryBytesPeak", "memoryPercentPeak"):
            if row.get(key) is not None:
                number(row[key], f"{name}.{key}")


def verify_receipt(path: Path) -> dict[str, Any]:
    receipt = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(receipt, dict):
        fail("receipt root must be an object")
    if receipt.get("schemaVersion") != 1 or receipt.get("kind") != "docker-cluster-live-benchmark":
        fail("unexpected receipt schema")
    if receipt.get("status") not in {"pending_external", "measured"}:
        fail("status must be pending_external or measured")
    for location, value in walk(receipt):
        field = location.rsplit(".", 1)[-1].split("[", 1)[0]
        if SECRET_KEY_RE.search(field) and field not in {"credentialsPersisted", "requiresRuntimeCredentials"}:
            fail(f"secret-like field present at {location}")
        if isinstance(value, str):
            if LOCAL_PATH_RE.search(value):
                fail(f"local path present at {location}")
            if "Bearer " in value or "sk-" in value:
                fail(f"credential material present at {location}")
    if receipt["status"] == "pending_external":
        verify_pending(receipt)
    else:
        verify_measured(receipt)
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", nargs="?", type=Path, default=DEFAULT_RECEIPT)
    args = parser.parse_args(argv)
    receipt = verify_receipt(args.receipt)
    print(f"DOCKER_CLUSTER_RECEIPT_OK status={receipt['status']} path={args.receipt.name}")
    if receipt["status"] == "pending_external":
        print("DOCKER_CLUSTER_MEASURED=0 reason=external Docker/MySQL evidence is still pending")
    else:
        print("DOCKER_CLUSTER_MEASURED=1 replication=confirmed stats=present")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
