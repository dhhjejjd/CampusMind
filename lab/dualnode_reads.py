"""Local HTTP read benchmark. Run from the project root after building target/ROOT.war.

Only disposable Tomcats on two new loopback ports are supported. No existing
endpoint, persisted user store, proxy, model service or external URL is used.
The historical schedule reproduces the earlier workload, not its exact timings.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
import gzip
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.parse import urlencode
import zlib

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "lab"))
import run_spring_checks as fixture

BOARD = "/api/board"
ME, HISTORY, STATE, PLAN = MIXED = (
    "/api/auth/me", "/api/history", "/api/state", "/compat/personal-plan"
)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def schedule(paths, total, users, students, historical=False):
    """Each endpoint independently cycles through node/account pairs."""
    for i in range(total):
        cycle, index = divmod(i, len(paths))
        path = paths[index]
        eligible = students if path == PLAN else users
        node = i % 2 if historical else (cycle + index) % 2
        slot = i if historical else cycle // 2 + index
        yield node, path, eligible[slot % len(eligible)]


def request(port, path, token=None, fields=None):
    headers = {"Accept-Encoding": "gzip"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if fields:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    with closing(HTTPConnection("127.0.0.1", port, timeout=8)) as conn:
        conn.request("POST" if fields else "GET", path,
                     urlencode(fields) if fields else None, headers)
        with conn.getresponse() as response:
            raw = response.read()
            encoded = response.getheader("Content-Encoding", "identity").lower()
            node = response.getheader("X-Node")
            return response.status, encoded, node == f"portable-{port}", raw


def body(encoding, raw):
    if encoding == "gzip":
        raw = gzip.decompress(raw)
    elif encoding != "identity":
        raise ValueError("unexpected encoding")
    return json.loads(raw)


def valid(path, data, user):
    if path == HISTORY:
        return isinstance(data, list)
    if not isinstance(data, dict) or "error" in data:
        return False
    if path == ME:
        return data.get("user") == user
    if path == PLAN:
        return (data.get("owner") == user and type(data.get("revision")) is int
                and isinstance(data.get("saved"), list))
    if path in (STATE, BOARD):
        needed = ("events", "notices", "mine") if path == STATE else ("events", "entries")
        return all(isinstance(data.get(k), list) for k in needed)
    return False


def sign_in(ports, vault):
    tokens, students = {}, []
    for user, password in sorted(vault.items()):
        if user == "s999":  # ineligible fixture
            continue
        status, enc, node_ok, raw = request(ports[0], "/api/auth/login",
                                            fields={"user": user, "password": password})
        require(status == 200 and node_ok, "fixture login failed")
        login = body(enc, raw)
        tokens[user] = login["token"]
        if login["role"] == "student":
            students.append(user)
        for port in ports:
            status, enc, node_ok, raw = request(port, ME, tokens[user])
            require(status == 200 and node_ok and valid(ME, body(enc, raw), user),
                    "session rejected or misattributed")
    require(len(tokens) == 10 and len(set(tokens.values())) == 10 and len(students) == 3,
            "fixture account population changed")
    for port in ports:
        for path in (ME, HISTORY, PLAN):
            require(request(port, path)[0] == 401, "protected path accepted anonymous request")
        require(request(port, BOARD)[0] == 200, "public board unavailable")
    return tokens, students


def measure(ports, tokens, students, paths, count, workers, historical):
    jobs = list(schedule(paths, count, list(tokens), students, historical))

    def one(job):
        node, path, user = job
        start = time.perf_counter()
        status, enc, ok = 0, "", False
        try:
            status, enc, node_ok, raw = request(ports[node], path, tokens[user])
            ok = status == 200 and node_ok and valid(path, body(enc, raw), user)
        except (HTTPException, OSError, EOFError, ValueError, zlib.error):
            ok = False
        return status, enc, ok, (time.perf_counter() - start) * 1000

    begin = time.perf_counter_ns()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        samples = list(pool.map(one, jobs))
    elapsed = time.perf_counter_ns() - begin
    times = sorted(t for _, _, ok, t in samples if ok)
    by_path = {}
    for path in paths:
        by_path[path] = []
        for node in range(2):
            rows = [(u, enc, ok) for (n, p, u), (_, enc, ok, _) in zip(jobs, samples)
                    if n == node and path == p]
            by_path[path].append(dict(node=node + 1, attempts=len(rows),
                                      valid=sum(ok for _, _, ok in rows),
                                      accounts=len({u for u, _, ok in rows if ok}),
                                      gzip=sum(enc == "gzip" and ok for _, enc, ok in rows)))
    return dict(concurrency=workers, attempts=count, elapsed_ns=elapsed,
                status_counts=dict(Counter(str(s) for s, _, _, _ in samples)),
                validated=len(times), validated_rps=round(len(times) * 1e9 / elapsed, 2),
                latency_ms=({f"p{q}": round(times[math.ceil(len(times) * q / 100) - 1], 2)
                             for q in (50, 95, 99)} | {"mean": round(statistics.mean(times), 2)})
                if times else None, paths=by_path)


def exercise(ports, root, historical):
    vault = json.loads((root / "first/private-accounts.json").read_text("utf8"))
    tokens, students = sign_in(ports, vault)
    warm = measure(ports, tokens, students, (BOARD,), 40, 4, historical)
    require(warm["validated"] == 40, "board warmup failed")
    return [measure(ports, tokens, students, paths, count, workers, historical)
            for paths, count, workers in (((BOARD,), 2400, 16), (MIXED, 1200, 12))]


def run(root, historical):
    first, second, rmi, service = fixture.ports(4)
    tomcat = Path(os.environ.get("CM_TOMCAT", ROOT / ".runtime/apache-tomcat-10.1.34"))
    h2 = Path(os.environ.get("CM_H2", ROOT / ".runtime/h2.jar"))
    require(tomcat.joinpath("conf/server.xml").is_file(), "Tomcat runtime is unavailable")
    require(h2.is_file(), "H2 runtime is unavailable")
    common = ["--tomcat", tomcat,
              "--h2", h2, "--bind-host", "127.0.0.1",
              "--rmi-port", rmi, "--rmi-service-port", service]
    with fixture.node(root, "a", [*common, "--port", first, "--data", root / "first"]) as log:
        fixture.ready(f"http://127.0.0.1:{first}", log)
        match = re.search(r"TCP server running at tcp://[^: ]+:(\d+)",
                          log.read_text("utf8", errors="replace"))
        require(match, "missing isolated H2 port")
        args = [*common, "--port", second, "--data", root / "second",
                "--second", "--shared-h2-port", match[1]]
        with fixture.node(root, "b", args) as peer:
            fixture.ready(f"http://127.0.0.1:{second}", peer)
            return exercise((first, second), root, historical)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--historical", action="store_true",
                        help="replay original index pairing with new response validation")
    opts = parser.parse_args()
    war = ROOT / "target/ROOT.war"
    h2_path = Path(os.environ.get("CM_H2", ROOT / ".runtime/h2.jar"))
    report = dict(kind="synthetic-loopback-http-reads-v2", topology="2 Tomcat + shared H2 + RMI",
                  system=platform.system(), python=platform.python_version(), cpu_count=os.cpu_count(),
                  war_sha256=digest(war), runner_sha256=digest(Path(__file__)),
                  h2_sha256=digest(h2_path), accounts=10, students=3,
                  schedule="historical" if opts.historical else "balanced")
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "JAVA_HOME", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL"
    }}
    require(shutil.disk_usage(tempfile.gettempdir()).free >= 512 * 1024**2,
            "need at least 512 MiB free for temporary Tomcat and H2 files")
    with tempfile.TemporaryDirectory(prefix="campus-http-") as tmp:
        root = Path(tmp)
        env.update(HOME=tmp, USERPROFILE=tmp, NO_PROXY="*", TMP=tmp, TEMP=tmp, TMPDIR=tmp,
                   CAMPUS_SECRET_DIR=str(root / "empty"),
                   CAMPUS_ATTENDANCE_ENV="synthetic", PYTHONDONTWRITEBYTECODE="1")
        with patch.dict(os.environ, env, clear=True):
            report["suites"] = run(root, opts.historical)
    require(digest(war) == report["war_sha256"], "WAR changed during run")
    report["utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(json.dumps(report, indent=2))
    require(all(s["attempts"] == s["validated"] for s in report["suites"]), "invalid samples")


if __name__ == "__main__":
    main()
