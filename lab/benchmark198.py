"""A synthetic, loopback-only service benchmark. No remote target or credential arguments."""
from hashlib import sha256
import json
import math
import platform
import secrets
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

import demand195 as demand
import help192
import plan_save175 as fixture
from plan_save175 import require
from rounds188 import Campus, FIRST, SECOND, UI_PAIR


def benchmark(port, vault):
    site = Campus(port, vault)
    learners = list(FIRST + SECOND + UI_PAIR)
    for n in range(4):
        user = "bench198_" + str(n)
        account = dict(user=user, password=secrets.token_urlsafe(24))
        fixture.call(port, "/api/auth/register", form=account)
        site.tokens[user] = fixture.call(port, "/api/auth/login", form=account)[1]["token"]
        learners.append(user)
    require(len(set(learners)) == 10, "ten independent participants")
    selected = ["boundary", "travel"]
    requests = []
    for i, uid in enumerate(learners):
        topic = selected[i % 2]
        rid = demand.register(site, uid, topic)
        require(demand.register(site, uid, topic) == rid, "duplicate request changed identity")
        demand.post(site, uid, "optin", rid=rid, consent="1")
        requests.append((uid, rid))
    def groups():
        return {r["topic"]: r["band"] for r in demand.post(site, "club")["items"]}
    require(groups() == dict.fromkeys(selected, "5–9 人"), "wrong grouping or threshold")
    samples = {}
    def measure(name, call):
        for _ in range(5):
            call()
        data = []
        for i in range(60):
            start = perf_counter_ns()
            call()
            data.append(round((perf_counter_ns() - start) / 1e6, 4))
        samples[name] = dict(p50=round(median(data), 4), p95=sorted(data)[math.ceil(.95*len(data))-1],
                             milliseconds=data)
    measure("own_requests", lambda: help192.call(site, learners[0]))
    measure("club_summary", groups)
    require(groups() == dict.fromkeys(selected, "5–9 人"), "read changed data")
    for i, (uid, rid) in enumerate(requests):
        demand.withdraw(site, uid, rid)
        if i == 0:
            require(groups() == {"travel": "5–9 人"}, "withdrawal did not suppress the affected topic")
    require(not groups(), "withdrawn participant still counted")
    print(json.dumps(dict(environment="synthetic / loopback / disposable H2 + Tomcat",
                          war=sha256((fixture.ROOT/"target/ROOT.war").read_bytes()).hexdigest(),
                          os=platform.system()+" "+platform.release(), arch=platform.machine(),
                          python=platform.python_version(), warmups=5, serial_calls_per_endpoint=60,
                          method="HTTP at client, includes serialization and parsing. Median and nearest-rank p95.",
                          actual="20 submissions, 10 unique requests, 2 distinct topics at threshold, 1 then 0 displayed",
                          samples=samples), ensure_ascii=True), flush=True)


if __name__ == "__main__":
    with patch.object(fixture, "checks", benchmark):
        fixture.isolated()
