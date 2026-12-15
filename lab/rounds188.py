"""Real HTTP consent tests on one disposable H2 + Tomcat. Never accepts a target URL.

python -B lab/rounds188.py              # API, then browser on a fresh event
python -B lab/rounds188.py --api-only   # API only
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import secrets
import subprocess
import time
from unittest.mock import patch
from urllib import error, parse, request
from uuid import uuid4

import plan_save175 as fixture
from plan_save175 import require


FIRST = ("s003", "trial188_01")
SECOND = ("trial188_02", "trial188_03")
UI_PAIR = ("s001", "s002")
OTHER_STAFF = ("club2", "admin", "gate", "operations", "reviewer")
DEVICES = ["PC-01"]


class Campus:
    def __init__(self, port, vault):
        require(vault.parent.name.startswith("cm175-") and vault.name == "private-accounts.json"
                and 1024 < port < 65536 and port not in fixture.BLOCKED, "temporary fixture required")
        self.port, self.vault = port, vault
        self.tokens = {}
        credentials = json.loads(vault.read_text("utf-8-sig"))

        def login(uid, password):
            form = {"user": uid, "password": password}
            self.tokens[uid] = fixture.call(port, "/api/auth/login", form=form)[1]["token"]

        login("club", credentials["club"])
        state = self.call("club", "/api/state")
        require(state["mode"] == "本机集成", "H2 profile required before any writes")
        self.now = state["updated"] // 1000
        for uid in (*OTHER_STAFF, FIRST[0], *UI_PAIR):
            login(uid, credentials[uid])
        # Reserve both built-in browser participants for a clean inbox in the UI case.
        for uid in (FIRST[1], *SECOND):
            password = secrets.token_urlsafe(24)
            fixture.call(port, "/api/auth/register", form={"user": uid, "password": password})
            login(uid, password)

    def call(self, uid, path, form=None):
        return fixture.call(self.port, path, self.tokens[uid], form)[1]

    def api(self, uid, path, body=None, expected=200, method=None):
        headers = {"Authorization": "Bearer " + self.tokens[uid]} if uid else {}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        req = request.Request(f"http://127.0.0.1:{self.port}" + path, data, headers, method=method)
        http = request.build_opener(request.ProxyHandler({}), fixture.NoRedirect())
        try:
            response = http.open(req, timeout=12)
        except error.HTTPError as exc:
            response = exc
        with response:
            label = f"{req.get_method()} {path.split('?')[0]} got {response.status}, expected {expected}"
            require(response.status == expected, label)
            if expected != 200:
                return None
            if path.startswith(("/api/rounds", "/api/rehearsal?")):
                require("no-store" in response.headers.get("Cache-Control", ""), "response must not be cached")
                require(response.headers.get("X-Read-Source") == "primary", "expected authoritative status")
            return json.load(response)


class Event:
    """Two real pairs in booking order. Only the second pair should receive an invitation."""

    def __init__(self, site, day, second=SECOND, capacity=4):
        self.site, self.students = site, FIRST + second
        self.start = (site.now // 60) * 60 + day * 86400
        self.end = self.start + 3600
        draft = {"title": f"数据库实践课 · 第 {day - 20} 场", "place": "文理楼", "capacity": capacity,
                 "starts": self.start, "ends": self.end, "deadline": self.start - 3600}
        self.id = site.call("club", "/api/create", draft)["id"]
        self.path = f"/api/v2/events/{self.id}"

        def current():
            return next(e for e in site.call("club", "/api/state")["events"] if e["id"] == self.id)

        initial = current()
        require(initial["phase"] == "draft", "new draft")
        resources = [{"kind": "device", "key": key} for key in (*DEVICES, "投影仪-01")]
        schedule = {"venue": draft["place"], "starts": self.start, "ends": self.end,
                    "revision": initial["revision"], "resources": resources}
        site.api("club", self.path + "/schedule", schedule, method="PUT")
        site.call("club", "/api/submit", {"id": self.id, "revision": current()["revision"]})
        site.call("admin", "/api/approve", {"id": self.id, "revision": current()["revision"]})
        published = current()
        require(published["phase"] == "live", "approved event")
        self.revision = published["revision"]
        for uid in self.students:
            result = site.call(uid, "/api/join", {"id": self.id})
            require(result["ticketState"] == "booked", "expected confirmed ticket")
        self.teams = []
        for i, (leader, member) in enumerate((FIRST, second), 1):
            team = site.api(leader, self.path + "/teams", {"name": f"实践小组{i}", "capacity": 2})["data"]
            self.teams.append(team)
            endpoint = self.path + "/teams/" + team
            require(site.call(member, endpoint + "/join", {})["data"] == 2, "join pair")
            require(site.call(leader, endpoint + "/finalize", {})["data"] == 2, "finalize pair")
        host = self.status()
        require(host["stage"] == "none" and host["devices"] == DEVICES and host["revision"] == self.revision,
                "only scheduled workstations should be selectable")
        require((host["starts"], host["ends"]) == (self.start, self.end), "server schedule")
        self.original = self.facts()

    def facts(self):
        """Compare original tickets, membership, event times, revisions and resources, excluding notifications."""
        host = self.site.call("club", self.path)["data"]
        require(len(host["teams"]) == 2 and all(t["stage"] == "ready" and t["members"] == 2
                for t in host["teams"]), "two finalized pairs")
        tickets = []
        for i, uid in enumerate(self.students):
            mine = [t for t in self.site.call(uid, "/api/state")["mine"] if t["event_id"] == self.id]
            require(len(mine) == 1 and mine[0]["state"] == "booked", "one original ticket per participant")
            tickets.append(mine[0])
            teams = self.site.call(uid, self.path)["data"]["teams"]
            require([t["id"] for t in teams if t["mine"]] == [self.teams[i // 2]], "same team")
            require([t["id"] for t in teams if t["captain"]] ==
                    ([self.teams[i // 2]] if i % 2 == 0 else []), "same team captain")
        return tickets, host["teams"], host["revision"], host["starts"], host["ends"], sorted(
            (x["kind"], x["resource_key"], x["starts"], x["ends"]) for x in host["resources"])

    def notices(self):
        def ids(uid):
            rows = self.site.call(uid, "/api/state")["notices"]
            return {row["id"] for row in rows if row["event_id"] == self.id}
        return tuple(ids(uid) for uid in self.students)

    def status(self, uid="club", expected=200):
        return self.site.api(uid, f"/api/rounds?id={self.id}", expected=expected)

    def send(self, uid, payload, expected=200):
        return self.site.api(uid, "/api/rounds", payload, expected)

    def vote(self, uid, plan, action="agree", expected=200):
        payload = {"eventId": self.id, "action": action, "planId": plan["planId"]}
        return self.send(uid, payload, expected)

    def preview(self):
        args = {"id": self.id, "revision": self.revision, "desks": 1, "extra": 1}
        return self.site.api("club", "/api/rehearsal?" + parse.urlencode(args))

    def invite(self, seconds=3600):
        result = self.preview()
        require(result["feasible"] and result["proposals"] == [{"index": 2, "size": 2}], "second pair selected")
        return {"eventId": self.id, "action": "invite", "requestId": str(uuid4()), "revision": self.revision,
                "snapshot": result["snapshot"], "desks": 1, "extra": 1, "devices": DEVICES,
                "split": self.start + 1800, "replyUntil": result["now"] + seconds}


def check_consent(site):
    event = Event(site, 21)
    invitation = event.invite()
    before = event.notices()
    for uid in OTHER_STAFF:
        event.status(uid, expected=403)
    for uid in (*OTHER_STAFF, SECOND[0]):
        event.send(uid, invitation, expected=403)
    site.api("club", f"/api/rounds?id={event.id}&id={event.id}", expected=400)
    for invalid in ({"desks": 0}, {"desks": 49}, {"extra": "1"}, {"devices": []}, {"devices": ["投影仪-01"]},
                    {"devices": DEVICES * 2}, {"devices": ["PC-01", "PC-02"]}, {"requestId": "bad"},
                    {"snapshot": "bad"}, {"students": list(FIRST)}, {"split": event.start + 299},
                    {"split": event.end - 299}, {"replyUntil": event.start + 1}, {"replyUntil": site.now}):
        event.send("club", dict(invitation, **invalid), expected=400)
    for stale in ({"devices": ["PC-02"]}, {"snapshot": "0" * 64}, {"revision": event.revision + 1}):
        event.send("club", dict(invitation, **stale), expected=409)
    require(event.status()["stage"] == "none" and event.notices() == before, "rejected requests must not notify")

    # The same form can arrive twice, including from different browser tabs.
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, retry = pool.map(lambda _: event.send("club", invitation), range(2))
    require(first["planId"] == retry["planId"] and first["version"] == retry["version"], "idempotent invite")
    event.send("club", dict(invitation, split=event.start + 900), expected=409)
    event.send("club", dict(invitation, requestId=str(uuid4())), expected=409)
    host = event.status()
    require(host["stage"] == "pending" and host["invitedCount"] == 2 and host["agreeCount"] == 0
            and host["deviceKeys"] == DEVICES and host["planId"] == first["planId"], "one open plan")
    require(all(uid not in json.dumps(host) for uid in event.students), "host must not receive student IDs")
    after = event.notices()
    require([len(a - b) for a, b in zip(after, before)] == [0, 0, 1, 1], "one notice per affected person")
    for uid in FIRST:
        private = event.status(uid)
        require(private["stage"] == "none" and set(private) == {"eventId", "stage", "now"}, "no invitation leak")
        event.vote(uid, host, expected=403)
    for uid in SECOND:
        private = event.status(uid)
        require(private["stage"] == "pending" and private["choice"] == "pending" and private["round"] == 2
                and private["planId"] == host["planId"], "own ballot")
        require(set(private) <= {"eventId", "stage", "now", "choice", "round", "planId", "split",
                                 "replyUntil", "starts", "ends", "checkinStart", "checkinStop"}, "unexpected participant details")
    leader, partner = SECOND
    event.vote("club", host, expected=403)
    event.send(leader, {"eventId": event.id, "action": "agree", "planId": host["planId"], "uid": partner}, 400)
    with ThreadPoolExecutor(max_workers=2) as pool:
        votes = list(pool.map(lambda _: event.vote(leader, host), range(2)))
    require(all(v["choice"] == "agree" for v in votes), "same-person retries should agree once")
    single = event.status()
    require(single["agreeCount"] == 1 and single["stage"] == "pending" and single["version"] == host["version"] + 1
            and event.status(partner)["choice"] == "pending", "captain cannot consent for a teammate")
    require(event.notices() == after, "duplicate replies must not resend invitations")
    event.vote(partner, host)
    ready = event.status()
    require(ready["stage"] == "ready" and ready["agreeCount"] == 2, "two distinct replies required")
    require(event.facts() == event.original, "agreement must not execute the change")
    event.vote(leader, host, "decline")
    require(event.status()["stage"] == "declined" and event.status(leader)["choice"] == "decline",
            "withdrawn consent stops the plan")
    event.vote(leader, host, expected=409)
    event.send("club", dict(invitation, requestId=str(uuid4())), expected=409)
    protected = event.preview()
    require(protected["fixed"] == 1 and protected["proposals"] == [{"index": 1, "size": 2}],
            "refused pair must stay together in the first round")
    # A fresh, valid replan can only invite the other pair. Exercise both inclusive boundaries.
    new_request = dict(invitation, requestId=str(uuid4()), snapshot=protected["snapshot"],
                       split=event.start + 300, replyUntil=event.start)
    revised = event.send("club", new_request)
    require(revised["stage"] == "pending" and revised["planId"] != host["planId"], "new protected plan")
    require([len(a - b) for a, b in zip(event.notices(), after)] == [1, 1, 0, 0], "no re-invite after refusal")
    require(all(event.status(uid)["stage"] == "none" for uid in SECOND), "refusing team stays on original time")
    require(event.facts() == event.original, "decline must preserve original tickets, teams and schedule")
    print("PASS access, input, duplicate invitations and replies, individual consent, refusal protection", flush=True)


def check_lifecycle(site):
    event = Event(site, 22)
    leader, partner = SECOND
    short = event.invite(seconds=4)
    expired = event.send("club", short)
    require(expired["stage"] == "pending", "short invitation must initially be open")
    # Wait using the server timestamp, with a monotonic cap instead of changing the machine clock.
    deadline = time.monotonic() + 9
    status = expired
    while status["now"] < short["replyUntil"]:
        require(time.monotonic() < deadline, "server clock did not advance")
        time.sleep(min(1, short["replyUntil"] - status["now"]))
        status = event.status()
    require(status["stage"] == "expired", "deadline is exclusive")
    event.vote(leader, expired, expected=409)

    pending = event.send("club", event.invite())
    require(pending["planId"] != expired["planId"], "new request after expiry")
    event.vote(leader, expired, expected=409)
    withdraw = {"eventId": event.id, "planId": pending["planId"], "action": "withdraw",
                "version": pending["version"]}
    event.send("club2", withdraw, 403)
    event.send(leader, withdraw, 403)
    event.vote(leader, pending)
    event.send("club", withdraw, 409)
    latest = event.status()
    require(latest["stage"] == "pending" and latest["version"] > pending["version"], "stale host form blocked")
    event.send("club", dict(withdraw, version=latest["version"]))
    require(event.status()["stage"] == "withdrawn", "owner withdrawal")
    event.vote(partner, pending, expected=409)
    require(event.facts() == event.original, "expiry and withdrawal must not move students")

    old_form = event.invite()
    before_change = event.send("club", old_form)
    event.vote(leader, before_change)
    extra = UI_PAIR[0]
    waiting = site.call(extra, "/api/join", {"id": event.id})
    require(waiting["ticketState"] == "waiting" and event.status()["stage"] == "stale", "new waiting ticket")
    site.call(extra, "/api/cancel", {"id": event.id})
    require(event.facts() == event.original and event.status()["stage"] == "stale", "old votes must not revive")
    event.vote(partner, before_change, expected=409)
    event.send("club", dict(old_form, requestId=str(uuid4())), expected=409)
    print("PASS waiting list joined then left, old votes and preview remain invalid", flush=True)

    active = event.send("club", event.invite())
    event.vote(leader, active)
    rule = {"id": event.id, "revision": 0, "mode": "personal", "entrance": "北入口",
            "register": 0, "show": event.start, "start": event.start, "stop": event.end}
    require(site.call("club", "/api/attendance/configure", rule)["status"] == "saved", "new attendance rule")
    event.vote(partner, active, expected=409)
    require(event.status()["stage"] == "stale", "check-in change must invalidate the plan")
    require(event.facts() == event.original, "stale plan must not move students")
    print("PASS expiry, old plan replay, versioned withdrawal and live check-in rule invalidation", flush=True)


def check_browser(site):
    event = Event(site, 23, UI_PAIR)
    event.invite()  # Validate the selected pair, without sending anything.
    env = {k: v for k, v in os.environ.items() if k.upper() == "CAMPUS_BROWSER"
           or not k.upper().startswith(("CAMPUS_", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
    env.update(CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault), CM_EVENT_ID=str(event.id))
    subprocess.run(["node", "lab/rounds188.cjs"], cwd=fixture.ROOT, check=True, timeout=180, env=env)
    require(event.facts() == event.original, "browser changed original tickets, membership or schedule")
    print("PASS original tickets, membership and schedule preserved after browser test", flush=True)


def verify(port, vault, browser=True):
    site = Campus(port, vault)
    check_consent(site)
    check_lifecycle(site)
    if browser:
        check_browser(site)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="skip the browser case")
    options = parser.parse_args()
    with patch.object(fixture, "checks", lambda port, vault: verify(port, vault, not options.api_only)):
        fixture.isolated()
