"""Real peer-study HTTP checks on two disposable loopback Tomcats and one fresh H2.

python -B lab/peer193.py             # API, Android transport on JVM, browser
python -B lab/peer193.py --api-only  # no Android or browser dependencies
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import copy
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Barrier
from uuid import uuid4

import psutil
import help192
import plan_save175 as fixture
from plan_save175 import ROOT, require
from rounds188 import Campus, FIRST, SECOND, OTHER_STAFF, UI_PAIR


PATH = "/compat/peer-study"
TUTOR, MENTOR = FIRST
WEB, MOBILE = UI_PAIR
TOPIC = "boundary"


def command(action, key=None, **fields):
    return dict(action=action, id=key or str(uuid4()), **fields)


def post(site, uid, form, expected=(200,)):
    status, body = fixture.call(site.port, PATH, site.tokens.get(uid, ""), form, expected)
    if status == 200:
        require(body == {"id": form["id"]}, "unexpected response to " + form["action"])
    return status


def read(site, uid):
    view = site.call(uid, PATH)
    require(set(view) == {"now", "skills", "slots", "bookings"}, "private response envelope")
    if uid == "admin":
        require(not view["slots"] and not view["bookings"], "administrator sees private reservations")
    for key, fields in (("skills", {"id", "topic", "state"} | ({"student"} if uid == "admin" else set())),
                        ("slots", {"id", "topic", "starts", "capacity", "available", "mine"}),
                        ("bookings", {"id", "slot", "topic", "starts", "expires", "state", "mentor"})):
        rows = view[key]
        require(all(set(row) == fields for row in rows), "unexpected private fields in " + key)
        view[key] = {row["id"]: row for row in rows}
        require(len(view[key]) == len(rows), "duplicate " + key)
    return view


def offer(site, hours, capacity=1):
    return command("offer", topic=TOPIC, starts=site.now + hours * 3600, capacity=capacity)


def qualify(site, other, uid):
    form = command("apply", topic=TOPIC)
    key = form["id"]
    post(site, uid, form)
    post(other, uid, form)
    pending = read(other, uid)["skills"][key]
    require(pending == dict(id=key, topic=TOPIC, state="pending")
            and read(site, "admin")["skills"][key] == dict(pending, student=uid), "private application")
    post(other, uid, offer(site, 5), (403,))
    approve = command("approve", key)
    for actor in (uid, "club", "reviewer"):
        post(site, actor, approve, (403,))
    post(other, "admin", approve)
    post(site, "admin", approve)
    require(read(other, uid)["skills"][key]["state"] == "approved", "qualification not recorded")
    return key


def check_access(site, other):
    for uid in (None, "club", *OTHER_STAFF):
        if uid == "admin":
            continue
        expected = (403,) if uid else (401, 403)
        fixture.call(site.port, PATH, site.tokens.get(uid, ""), expected=expected)
        post(site, uid, command("apply", topic=TOPIC), expected)
    key = qualify(site, other, MENTOR)
    form = offer(site, 6)
    for extra in (dict(capacity=0), dict(capacity=4), dict(starts=site.now),
                  dict(starts=site.now + 8 * 86400), dict(student=SECOND[0])):
        post(site, MENTOR, dict(form, **extra), (400,))
    post(site, MENTOR, form)
    post(other, MENTOR, form)
    post(site, MENTOR, dict(form, capacity=2), (409,))
    post(other, MENTOR, dict(offer(site, 6), starts=form["starts"] + 899), (409,))
    slot = form["id"]
    published = read(other, MENTOR)["slots"][slot]
    require(published == dict(id=slot, topic=TOPIC, capacity=1, available=1,
                              starts=form["starts"], mine=True), "one open slot")
    post(site, SECOND[0], command("close", slot), (403,))
    for student, wrong in zip(SECOND, [help192.proposal(channel="group"), help192.proposal("travel")]):
        request = help192.call(site, student, wrong)
        view = read(other, student)
        require(not view["skills"] and not view["slots"], "wrong channel or topic disclosed an offer")
        post(other, student, command("hold", slot=slot), (403,))
        help192.call(site, student, command("withdraw", request["id"]))
        help192.call(other, student, help192.proposal())
        require(read(site, student)["slots"][slot] == dict(published, mine=False), "missing matched offer")
    print("PASS approval, role checks, time/capacity bounds and consent-scoped offers", flush=True)
    return key, slot


def booking(site, student, key, state, mentor=MENTOR):
    own = read(site, student)["bookings"][key]
    require(own["state"] == state and own["mentor"] is False and own["topic"] == TOPIC,
            "learner expected " + state)
    require(read(site, mentor)["bookings"][key] == dict(own, mentor=True), "mentor view disagrees")
    return own


def check_race(site, other, slot):
    gate = Barrier(2, timeout=10)
    attempts = {uid: command("hold", slot=slot) for uid in SECOND}

    def reserve(pair):
        node, uid = pair
        gate.wait()
        return post(node, uid, attempts[uid], (200, 409))

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(reserve, zip([site, other], SECOND)))
    require(sorted(codes) == [200, 409], "two contenders must produce exactly one hold")
    winner, loser = SECOND[codes.index(200)], SECOND[codes.index(409)]
    hold = attempts[winner]
    key = hold["id"]
    row = booking(other, winner, key, "held")
    require(row["slot"] == slot and 0 < row["expires"] - read(site, winner)["now"] <= 120
            and row["expires"] <= row["starts"], "invalid hold lifetime")
    for node in (site, other):
        post(node, winner, hold)
        require(booking(node, winner, key, "held") == row and not read(node, loser)["bookings"],
                "retry changed the hold or exposed it to another student")
        mentor = read(node, MENTOR)
        require(set(mentor["bookings"]) == {key} and mentor["slots"][slot]["available"] == 0,
                "last seat counted twice")
    read(site, "admin")
    for uid in (MENTOR, loser, "admin"):
        post(other, uid, command("accept", key), (403,))
    post(site, winner, command("decline", key))
    post(other, winner, command("decline", key))
    post(site, winner, hold, (409,))
    post(other, winner, command("accept", key), (409,))
    booking(site, winner, key, "declined")
    require(read(other, MENTOR)["slots"][slot]["available"] == 1, "decline failed to free capacity")

    fresh = command("hold", slot=slot)
    post(other, loser, fresh)
    new = fresh["id"]
    for node in (site, other):
        post(node, loser, command("accept", new))
    booking(site, loser, new, "accepted")
    post(other, winner, command("cancel", new), (403,))
    post(site, MENTOR, command("close", slot))
    post(other, MENTOR, command("close", slot))
    post(other, loser, command("accept", new), (409,))
    booking(other, loser, new, "cancelled")
    require(slot not in read(site, winner)["slots"], "closed offer remains open")
    print("PASS two-node last seat 200/409, hold replay, private decisions, decline, reuse and close", flush=True)


def check_revocation(site, other, skill):
    # A session may begin before two minutes elapse. Check the cutoff without sleeping.
    starts = read(site, MENTOR)["now"] + 100
    early = command("offer", topic=TOPIC, starts=starts, capacity=1)
    post(site, MENTOR, early)
    short = command("hold", slot=early["id"])
    post(other, SECOND[0], short)
    require(booking(site, SECOND[0], short["id"], "held")["expires"] == starts,
            "hold must end no later than the scheduled start")
    post(site, MENTOR, command("close", early["id"]))
    post(other, MENTOR, early, (409,))
    post(other, SECOND[0], short, (409,))
    booking(other, SECOND[0], short["id"], "cancelled")

    form = offer(site, 8, 2)
    slot = form["id"]
    post(site, MENTOR, form)
    pending, confirmed = SECOND
    holds = {uid: command("hold", slot=slot) for uid in SECOND}
    for uid in SECOND:
        post(other, uid, holds[uid])
    post(site, confirmed, command("accept", holds[confirmed]["id"]))
    booking(other, confirmed, holds[confirmed]["id"], "accepted")
    # Withdrawing the underlying help releases only this learner’s seat.
    demand = help192.active(site, confirmed)[TOPIC]
    help192.call(site, confirmed, command("withdraw", demand["id"]))
    booking(other, confirmed, holds[confirmed]["id"], "cancelled")
    post(other, confirmed, holds[confirmed], (409,))
    require(read(other, MENTOR)["slots"][slot]["available"] == 1, "withdrawal affected wrong seat")
    help192.call(other, confirmed, help192.proposal())
    holds[confirmed] = command("hold", slot=slot)
    post(site, confirmed, holds[confirmed])
    post(other, confirmed, command("accept", holds[confirmed]["id"]))
    booking(site, confirmed, holds[confirmed]["id"], "accepted")
    booking(other, pending, holds[pending]["id"], "held")
    revoke = command("revoke", skill)
    post(site, MENTOR, revoke, (403,))
    post(other, "admin", revoke)
    require(read(site, MENTOR)["skills"][skill]["state"] == "revoked", "revocation ignored")
    post(site, MENTOR, offer(site, 10), (403,))
    post(site, "admin", command("approve", skill), (409,))
    for uid in SECOND:
        key = holds[uid]["id"]
        require(slot not in read(site, uid)["slots"], "revoked offer still visible")
        booking(site, uid, key, "cancelled")
    print("PASS clipped hold, withdrawal, revocation of held and accepted seats, stale approval", flush=True)


def tickets(site):
    return {uid: sorted((t["ticket_id"], t["event_id"], t["state"], t["expires"])
                        for t in site.call(uid, "/api/state")["mine"])
            for uid in (*FIRST, *SECOND, *UI_PAIR)}


def free_dates(site):
    busy = []
    for uid in (TUTOR, WEB, MOBILE):
        state = site.call(uid, "/api/state")
        held = {t["event_id"] for t in state["mine"] if t["state"] in ("booked", "in", "offered")}
        busy.extend((e["starts"], e["ends"]) for e in state["events"] if e["id"] in held)
    # Keep a separate time for each client case, away from fixture events.
    for hour in range(24, 144):
        start = site.now + hour * 3600
        if all(start + 900 <= a or start >= b for a, b in busy):
            yield hour


def clients(site, other, env, cp, browser):
    qualify(site, other, TUTOR)
    dates = free_dates(site)

    def publish():
        form = offer(site, next(dates))
        post(site, TUTOR, form)
        return form["id"]

    if cp:
        demand = help192.call(site, MOBILE, help192.proposal())
        for actions in [("decline",), ("accept", "mentor-cancel"), ("accept", "cancel")]:
            slot = publish()
            hold = command("hold", slot=slot)
            post(site, MOBILE, hold)
            for action in actions:
                subprocess.run(["java", "-cp", cp, "app.campusmind.mobile.PeerProbe",
                                str(site.vault.parent), str(site.port), str(other.port), MOBILE, TUTOR,
                                hold["id"], action], cwd=ROOT, env=env, check=True, timeout=60)
                state = {"accept": "accepted", "decline": "declined"}.get(action, "cancelled")
                booking(other, MOBILE, hold["id"], state, TUTOR)
            require(read(site, TUTOR)["slots"][slot]["available"] == 1, "seat not released")
            post(other, TUTOR, command("close", slot))
        help192.call(site, MOBILE, command("withdraw", demand["id"]))
    if browser:
        help192.call(site, WEB, help192.proposal())
        slot = publish()
        view = read(other, WEB)
        require(not view["bookings"] and set(view["slots"]) == {slot}
                and view["slots"][slot]["available"] == 1, "browser requires one fresh matching slot")
        ui = dict(env, CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault),
                  CM_PEER_SLOT=slot)
        if os.environ.get("CAMPUS_BROWSER"):
            ui["CAMPUS_BROWSER"] = os.environ["CAMPUS_BROWSER"]
        subprocess.run(["node", "lab/peer193.cjs"], cwd=ROOT, check=True, timeout=180, env=ui)


def verify(data, first, second, env, cp, browser):
    site = Campus(first, data / "private-accounts.json")
    other = copy(site)
    other.port = second
    require(other.call("club", "/api/state")["mode"] == "本机集成", "expected isolated second node")
    before = tickets(site)
    skill, slot = check_access(site, other)
    check_race(site, other, slot)
    check_revocation(site, other, skill)
    if cp or browser:
        clients(site, other, env, cp, browser)
    require(tickets(other) == before, "peer appointments changed original tickets")
    print("PASS six students' existing tickets unchanged", flush=True)


def compile_probe(data, tools, env):
    jar = tools / "json.jar"
    require(hashlib.sha256(jar.read_bytes()).hexdigest() ==
            "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed",
            "verified org.json 20240303 required")
    subprocess.run(["javac", "--release", "17", "-proc:none", "-encoding", "UTF-8", "-cp", str(jar),
                    "-d", str(data), "android/src/Api.java", "android/src/PeerApi.java",
                    "android/tools/PeerProbe.java"], cwd=ROOT, env=env, check=True, timeout=60)
    return os.pathsep.join(map(str, [data, jar]))


def stop(children):
    for child in reversed(children):
        if child.poll() is not None:
            continue
        owner = psutil.Process(child.pid)
        tree = [owner, *reversed(owner.children(recursive=True))]
        for process in tree:
            try:
                process.terminate()
            except psutil.NoSuchProcess:
                pass
        _, alive = psutil.wait_procs(tree, timeout=8)
        for process in alive:
            try:
                process.kill()
            except psutil.NoSuchProcess:
                pass
        require(not psutil.wait_procs(alive, timeout=5)[1], "temporary shutdown")


def run(mobile, browser):
    sys.path.insert(0, str(ROOT / "android/tools"))
    import lab176 as nodes

    ports = [int(nodes.pick()) for _ in range(4)]
    require(len(set(ports)) == 4 and fixture.BLOCKED.isdisjoint(ports) and min(ports) > 1024,
            "fresh ephemeral ports required")
    first, second, nodes.rmi, nodes.svc = map(str, ports)
    nodes.children = []
    print("WAR SHA256", hashlib.sha256((ROOT / "target/ROOT.war").read_bytes()).hexdigest(), flush=True)
    with tempfile.TemporaryDirectory(prefix="cm175-") as tmp:
        data = Path(tmp)
        nodes.env = {k: v for k, v in nodes.env.items() if not k.upper().startswith(("AI_", "DASHSCOPE"))}
        nodes.env.update(CAMPUS_SECRET_DIR=tmp, CAMPUS_ATTENDANCE_ENV="synthetic193", PYTHONDONTWRITEBYTECODE="1")
        cp = compile_probe(data, nodes.tools, nodes.env) if mobile else None
        try:
            nodes.start(first, data, [])
            db = None
            for child in psutil.Process(nodes.children[0].pid).children():
                args = child.cmdline()
                if "org.h2.tools.Server" in args:
                    db = args[args.index("-tcpPort") + 1]
            require(db and db.isdecimal(), "new shared H2 required")
            nodes.start(second, data / "secondary", ["--second", "--shared-h2-port", db])
            verify(data, int(first), int(second), nodes.env, cp, browser)
        finally:
            stop(nodes.children)
    print("PASS two temporary services stopped and data removed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="skip both clients")
    parser.add_argument("--skip-mobile", action="store_true", help="skip Android transport checks")
    parser.add_argument("--skip-browser", action="store_true", help="skip browser checks")
    args = parser.parse_args()
    run(not (args.api_only or args.skip_mobile), not (args.api_only or args.skip_browser))
