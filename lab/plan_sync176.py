"""Two independent sessions, two real HTTP routes, one disposable H2 fixture.

Run python -B lab/plan_sync176.py [--isolated]. No shared-service mode.
This exercises the Android and Web wire contracts, not either UI.
"""
import argparse
import concurrent.futures
import contextlib
import json
from pathlib import Path
import sys
import threading
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_save175 as fixture

require = fixture.require
WEB = "/compat/personal-plan"
MOBILE = "/personal-plan.jsp"


def check_cross_client(port, credentials):
    require(port not in fixture.BLOCKED and 1024 < port < 65536, "invalid test port")
    require(credentials.parent.name.startswith("cm175-"), "temporary fixture required")
    passwords = json.loads(credentials.read_text("utf-8-sig"))
    tokens = {}

    def get(session, endpoint):
        return fixture.call(port, endpoint, tokens[session])[1]

    def write(session, endpoint, snapshot, retained, expected=(200,)):
        payload = {"revision": snapshot["revision"],
                   "ids": ",".join(str(row["id"]) for row in retained),
                   "versions": ",".join(str(row["revision"]) for row in retained)}
        return fixture.call(port, endpoint, tokens[session], payload, expected)

    def ticket_state(session):
        state = get(session, "/api/state")
        require(state["mode"] == "本机集成", "expected local teaching profile")
        fields = ("id", "capacity", "booked", "offered", "waiting", "arrived")
        return (sorted(state["mine"], key=lambda t: t["ticket_id"]),
                sorted(tuple(e[key] for key in fields) for e in state["events"]))

    def both(revision, ids):
        web = get("web", WEB)
        mobile = get("mobile", MOBILE)
        require(web == mobile, "different plans across sessions")
        require(web["revision"] == revision, "unexpected plan revision")
        require([e["id"] for e in web["saved"]] == ids, "unexpected retained events")
        require(get("control", MOBILE) == control and get("control", WEB) == control,
                "control student's plan changed")
        for session, prior in baseline.items():
            require(ticket_state(session) == prior, "tickets or occupancy changed")
        return web

    try:
        for label, user in (("web", "s001"), ("mobile", "s001"), ("control", "s002")):
            login = fixture.call(port, "/api/auth/login", form={"user": user, "password": passwords[user]})[1]
            tokens[label] = login["token"]
            profile = get(label, "/api/auth/me")
            require(profile["user"] == user and profile["role"] == "student", "unexpected identity")
        require(len(set(tokens.values())) == 3, "independent login sessions required")
        baseline = {k: ticket_state(k) for k in tokens}
        require(baseline["web"] == baseline["mobile"], "initial student state mismatch")
        require({t["event_id"] for t in baseline["web"][0]} == {3}, "missing synthetic booking")
        require({t["event_id"] for t in baseline["control"][0]} == {3, 4}, "missing control bookings")
        state = get("web", "/api/state")
        events = {e["id"]: e for e in state["events"]
                  if e["phase"] == "live" and e["starts"] > state["updated"] // 1000}
        require({1, 3, 4} <= set(events), "expected synthetic future events")
        empty = get("control", WEB)
        require(empty["revision"] == 0 and not empty["saved"], "non-empty control fixture")
        write("control", WEB, empty, [events[4]])
        control = get("control", MOBILE)
        require(control["revision"] == 1 and [e["id"] for e in control["saved"]] == [4],
                "failed to seed distinct control plan")
        first = both(0, [])
        write("web", WEB, first, [events[3]])
        old_web = both(1, [3])
        mobile_copy = get("mobile", MOBILE)
        write("mobile", MOBILE, mobile_copy, [events[1], *mobile_copy["saved"]])
        pair = both(2, [1, 3])
        print("PASS two logins, Web save -> JSP read/modify -> Web read, revisions 0/1/2", flush=True)

        write("web", WEB, old_web, old_web["saved"], (409,))
        require(both(2, [1, 3]) == pair, "stale web write changed plan")
        retained = [e for e in pair["saved"] if e["id"] != 3]
        require(len(retained) == 1, "removal must retain the other item")
        write("mobile", MOBILE, pair, [dict(retained[0], revision=retained[0]["revision"]-1)], (409,))
        require(both(2, [1, 3]) == pair, "invalid event revision changed plan")
        write("web", WEB, pair, retained)
        one = both(3, [1])
        require(one["saved"] == retained, "surviving entry was not preserved")
        write("mobile", MOBILE, pair, [], (409,))
        require(both(3, [1]) == one, "stale JSP clear changed plan")
        print("PASS stale Web save, stale event revision and stale JSP clear all 409; removed #3, kept #1 and its snapshot", flush=True)

        barrier = threading.Barrier(2)
        def race(session, endpoint, selected):
            barrier.wait(timeout=8)
            status, result = write(session, endpoint, one, [events[selected]], (200, 409))
            return selected, status, result
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(race, "web", WEB, 3), pool.submit(race, "mobile", MOBILE, 4)]
            replies = [job.result() for job in jobs]
        require(sorted(status for _, status, _ in replies) == [200, 409], "expected exactly one writer")
        winner, _, receipt = next(result for result in replies if result[1] == 200)
        current = both(4, [winner])
        require(receipt["revision"] == 4 and receipt["saved"] == current["saved"], "winner receipt mismatch")
        write("mobile", MOBILE, current, [])
        cleared = both(5, [])
        write("web", WEB, current, current["saved"], (409,))
        require(both(5, []) == cleared, "stale page resurrected cleared entries")
        print("PASS concurrent Web/JSP writes 200+409, winner round-trip, clear at revision 5, stale restore refused", flush=True)
        print("PASS separate student's non-empty plan unchanged; ticket snapshots and event counters unchanged at all checkpoints", flush=True)
    finally:
        for token in tokens.values():
            with contextlib.suppress(Exception):
                fixture.call(port, "/api/auth/logout", token, {})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated", action="store_true", help="only supported mode; also the default")
    parser.parse_args()
    # Reuse the single-use local_run.py owner and its finally cleanup. No external port parameter.
    with patch.object(fixture, "checks", check_cross_client):
        fixture.isolated()
