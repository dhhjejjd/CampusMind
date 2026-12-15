"""End-to-end rehearsal on an isolated teaching WAR. No external fixture mode."""

import json
import os
import re
import secrets
import subprocess
from unittest.mock import patch
from urllib import error, parse, request

import plan_save175 as fixture
from plan_save175 import require


# Explicit output contract. The organizer may see counts, not the source roster.
PUBLIC_FIELDS = set((
    "eventId revision now validUntil snapshot booked arrived offered waiting groups "
    "fixed teams desks extra feasible shortage fixedShortage extraShortage "
    "movedPeople movedGroups proposals"
).split())


def verify(port, vault):
    require(vault.parent.name.startswith("cm175-") and vault.name == "private-accounts.json"
            and 1024 < port < 65536 and port not in fixture.BLOCKED, "temporary fixture required")
    passwords = json.loads(vault.read_text("utf-8-sig"))
    sessions = {}
    origin = "http://127.0.0.1:" + str(port)
    http = request.build_opener(request.ProxyHandler({}), fixture.NoRedirect())

    def login(user):
        sessions[user] = fixture.call(port, "/api/auth/login",
            form={"user": user, "password": passwords[user]})[1]["token"]

    def call(user, path, form=None):
        return fixture.call(port, path, sessions[user], form)[1]

    def exchange(user, path, body=None, expected=200, grant=None):
        headers = {"Authorization": "Bearer " + sessions[user]}
        if grant:
            headers["X-Campus-Grant"] = grant
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode()
        req = request.Request(origin + path, data=data, headers=headers)
        try:
            response = http.open(req, timeout=12)
        except error.HTTPError as exc:
            response = exc
        with response:
            require(response.status == expected,
                    f"{req.get_method()} {path.split('?')[0]} got {response.status}, expected {expected}")
            if path.startswith("/api/rehearsal?"):
                require("no-store" in response.headers.get("Cache-Control", ""), "preview must not be cached")
                if expected == 200:
                    require(response.headers.get("X-Read-Source") == "primary", "preview must read primary")
            return json.load(response) if expected == 200 else None

    login("club")
    state = call("club", "/api/state")
    require(state["mode"] == "本机集成", "H2 profile required")
    now = state["updated"] // 1000
    for uid in ("admin", "club2", "gate", "operations", "reviewer"):
        login(uid)
    students = ["s001", "s002", "s003"]
    # Only three eligible students ship with the teaching fixture. Register twelve
    # more via the real application; their random passwords never leave memory.
    for n in range(12):
        uid = f"trial187_{n:02}"
        passwords[uid] = secrets.token_urlsafe(24)
        fixture.call(port, "/api/auth/register", form={"user": uid, "password": passwords[uid]})
        students.append(uid)
    for uid in students:
        login(uid)

    start = now + 21 * 86400
    draft = {"title": "数据库实践课 · 双人协作", "place": "文理楼", "capacity": 14,
             "starts": start, "ends": start + 3600, "deadline": start - 3600}
    event = call("club", "/api/create", draft)["id"]
    phase_path = f"/api/v2/events/{event}"

    def current():
        data = call("club", "/api/state")
        return next(item for item in data["events"] if item["id"] == event)

    require(current()["phase"] == "draft", "new draft")
    call("club", "/api/submit", {"id": event, "revision": current()["revision"]})
    require(current()["phase"] == "pending", "submitted for approval")
    call("admin", "/api/approve", {"id": event, "revision": current()["revision"]})
    published = current()
    require(published["phase"] == "live", "approval")
    params = {"id": event, "revision": published["revision"], "desks": 6, "extra": 1}

    def preview(uid="club", expected=200, grant=None, **changes):
        query = parse.urlencode({**params, **changes}, doseq=True)
        result = exchange(uid, "/api/rehearsal?" + query, expected=expected, grant=grant)
        if expected == 200:
            require(set(result) == PUBLIC_FIELDS, "unexpected roster information")
            require(all(set(p) == {"index", "size"} for p in result["proposals"]), "unexpected member information")
            require(re.fullmatch("[a-f0-9]{64}", result["snapshot"]), "opaque snapshot")
            require(result["eventId"] == event and result["revision"] == published["revision"], "event binding")
            require(0 < result["validUntil"] - result["now"] <= 45, "preview time limit")
        return result

    for uid in students[:14]:
        require(call(uid, "/api/join", {"id": event})["ticketState"] == "booked", "confirmed ticket")
    team_ids = []
    for i in range(7):
        leader, partner = students[2*i:2*i+2]
        team = exchange(leader, phase_path + "/teams", {"name": f"实践小组{i+1}", "capacity": 2})["data"]
        team_ids.append(team)
        endpoint = phase_path + "/teams/" + team
        require(call(partner, endpoint + "/join", {})["data"] == 2, "joined team")
        if i == 6:
            forming = preview()
            require(forming["fixed"] == 1 and forming["teams"] == 7, "forming group protected")
            require(preview(desks=0, extra=7)["fixedShortage"] == 1, "fixed group cannot be moved")
        require(call(leader, endpoint + "/finalize", {})["data"] == 2, "finalized pair")

    preview(snapshot=forming["snapshot"], expected=409)
    ready = preview()
    require(ready["fixed"] == ready["waiting"] == 0, "all teams ready")
    require(call(students[-1], "/api/join", {"id": event})["ticketState"] == "waiting", "waiting ticket")
    preview(snapshot=ready["snapshot"], expected=409)
    print("PASS published event, seven real pairs, one waiting ticket, two stale roster checks", flush=True)

    # Demonstrate that a genuine delegate of this very club still cannot rehearse.
    call("operations", "/api/auth/grant", {"user": "s003", "role": "club", "scope": "club", "expires": now+3600})
    login("s003")  # Changing grants invalidates all existing sessions for the delegate.
    grant = next(g["gid"] for g in call("s003", "/api/auth/me")["grants"]
                 if g["role_name"] == "club" and g["scope_id"] == "club")

    def facts():
        host = call("club", "/api/state")
        overview = call("club", phase_path)["data"]
        require(len(overview["teams"]) == 7 and all(t["stage"] == "ready" and t["members"] == 2
                for t in overview["teams"]), "intact finalized pairs")
        records = []
        for i, uid in enumerate(students):
            state = call(uid, "/api/state")
            mine = [t for t in state["mine"] if t["event_id"] == event]
            require(len(mine) == 1 and mine[0]["state"] == ("booked" if i < 14 else "waiting"), "ticket state")
            records.append(mine[0])
            if i < 14:
                teams = call(uid, phase_path)["data"]["teams"]
                require([t["id"] for t in teams if t["mine"]] == [team_ids[i//2]], "original membership")
                require([t["id"] for t in teams if t["captain"]] == ([team_ids[i//2]] if i % 2 == 0 else []),
                        "original team leader")
        return (next(e for e in host["events"] if e["id"] == event), overview, records,
                [n for n in host["summary"] if n["event_id"] == event])

    before = facts()
    result = preview()
    for key, value in {"booked": 14, "arrived": 0, "offered": 0, "waiting": 1, "groups": 7, "teams": 7,
                       "fixed": 0, "desks": 6, "extra": 1, "feasible": True, "shortage": 1, "fixedShortage": 0,
                       "extraShortage": 0, "movedPeople": 2, "movedGroups": 1,
                       "proposals": [{"index": 7, "size": 2}]}.items():
        require(result[key] == value, "unexpected preview " + key)
    snapshot = result["snapshot"]
    full = preview(extra=0, snapshot=snapshot)
    require(not full["feasible"] and full["extraShortage"] == 1 and full["movedPeople"] == 0
            and full["proposals"] == [], "no space for a second round")
    keep = preview(desks=7, extra=0, snapshot=snapshot)
    require(keep["feasible"] and keep["shortage"] == keep["movedGroups"] == 0, "no move needed")
    preview(snapshot="0"*64, expected=409)
    preview(revision=published["revision"]+1, expected=409)
    for invalid in ({"desks": -1}, {"desks": [6, 7]}, {"extra": 10001}, {"snapshot": "invalid"}):
        preview(**invalid, expected=400)
    for uid in ("club2", "s001", "gate", "admin", "operations", "reviewer"):
        preview(uid, expected=403)
    preview("s003", expected=403, grant=grant)
    require(facts() == before, "rehearsal changed tickets, teams, event or notices")
    print("PASS 6+1, 6+0, 7+0, private projection, malformed input, stale version and 7 denied identities", flush=True)

    subprocess.run(["node", "lab/rehearsal187.cjs"], check=True, timeout=155,
                   env=dict(os.environ, CAMPUS_FIXTURE_PORT=str(port),
                            CAMPUS_UI_ACCOUNTS=str(vault), CM_EVENT_ID=str(event)))
    require(facts() == before, "browser changed tickets, teams, event or notices")
    preview(snapshot=snapshot)
    print("PASS API and browser leave all tickets, membership, approvals and notice counts unchanged", flush=True)


if __name__ == "__main__":
    with patch.object(fixture, "checks", verify):
        fixture.isolated()
