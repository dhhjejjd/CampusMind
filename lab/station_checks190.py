"""Two workstation assignment and check-in checks for a caller-owned disposable Campus fixture."""

import time
from urllib.parse import urlencode
from uuid import uuid4

from plan_save175 import require
from rounds188 import Event, FIRST, SECOND, UI_PAIR


DEVICES = ["PC-01", "PC-02"]
GROUPS = (FIRST, SECOND, (UI_PAIR[0],), (UI_PAIR[1],))
PARTICIPANTS = FIRST + SECOND + UI_PAIR
ENTRANCE = "文理楼主入口"


def setup(site):
    event = Event(site, 28, capacity=6)
    resources = [{"kind": "device", "key": key} for key in (*DEVICES, "投影仪-01")]
    schedule = {"venue": "文理楼", "starts": event.start, "ends": event.end,
                "revision": event.revision, "resources": resources}
    site.api("admin", event.path + "/schedule", schedule, method="PUT")
    status = event.status()
    require(status["devices"] == DEVICES and status["revision"] == event.revision + 1, "two reserved PCs")
    event.revision = status["revision"]
    for uid in UI_PAIR:
        require(site.call(uid, "/api/join", {"id": event.id})["ticketState"] == "booked", "individual ticket")

    # This event alone explicitly opens early. Confirmation must preserve the configured gate window.
    opens = status["now"] - 1
    rule = {"id": event.id, "revision": 0, "mode": "personal", "entrance": ENTRANCE,
            "register": 0, "show": opens, "start": opens, "stop": event.end}
    require(site.call("club", "/api/attendance/configure", rule)["status"] == "saved", "early check-in rule")
    gate = site.call("gate", "/api/attendance/status", {"id": event.id})
    require(gate["startAt"] == opens <= gate["serverTime"] < event.start and gate["stopAt"] == event.end
            and gate["entrance"] == ENTRANCE and gate["mode"] == "personal" and gate["entries"] == [],
            "explicit early window at authorized entrance, no arrivals")
    return event, opens


def confirm(event):
    query = urlencode({"id": event.id, "revision": event.revision, "desks": 2, "extra": 2})
    preview = event.site.api("club", "/api/rehearsal?" + query)
    require(preview["feasible"] and preview["booked"] == 6 and preview["groups"] == 4 and preview["teams"] == 2
            and preview["proposals"] == [{"index": 3, "size": 1}, {"index": 4, "size": 1}],
            "move two solo bookings, leave both larger groups intact")
    # Deliberately reverse the input so no assertion relies on the order of the request array.
    invite = {"eventId": event.id, "action": "invite", "requestId": str(uuid4()), "revision": event.revision,
              "snapshot": preview["snapshot"], "desks": 2, "extra": 2, "devices": DEVICES[::-1],
              "split": event.start + 1800, "replyUntil": preview["now"] + 3600}
    pending = event.send("club", invite)
    require(pending["stage"] == "pending" and pending["invitedCount"] == 2, "only second round invited")
    for uid in UI_PAIR:
        require(event.vote(uid, pending)["choice"] == "agree", "each individual consents")
    ready = event.status()
    require(ready["stage"] == "ready" and ready["agreeCount"] == 2, "two independent replies")
    return event.send("club", {"eventId": event.id, "action": "confirm",
                               "planId": ready["planId"], "version": ready["version"]})


def assignments(event, host, opens):
    require(host["stage"] == "confirmed" and host["receiptCount"] == 6
            and sorted(host["deviceKeys"]) == DEVICES, "six receipts and two stations")
    rows = {uid: event.status(uid) for uid in PARTICIPANTS}
    require(len({row["receiptId"] for row in rows.values()}) == 6, "one distinct receipt per student")
    used = {1: set(), 2: set()}
    for index, group in enumerate(GROUPS):
        number = 1 if index < 2 else 2
        stations = {rows[uid]["deviceKey"] for uid in group}
        require(len(stations) == 1 and used[number].isdisjoint(stations), "one exclusive station per group")
        used[number].update(stations)
        for uid in group:
            row = rows[uid]
            require(row["stage"] == "confirmed" and row["round"] == number and row["planId"] == host["planId"]
                    and row["choice"] == ("kept" if number == 1 else "agree"), "correct personal assignment")
            require((row["starts"], row["split"], row["ends"]) == (event.start, event.start + 1800, event.end)
                    and (row["checkinStart"], row["checkinStop"]) == (opens, event.end),
                    "disjoint rounds with the original shared check-in window")
    require(used[1] == used[2] == set(DEVICES), "both physical stations reused in the second round")
    return {uid: {key: value for key, value in row.items() if key != "now"} for uid, row in rows.items()}


def tickets(event):
    result = {}
    for uid in PARTICIPANTS:
        rows = [t for t in event.site.call(uid, "/api/state")["mine"] if t["event_id"] == event.id]
        require(len(rows) == 1, "one ticket per participant")
        result[uid] = (rows[0]["ticket_id"], rows[0]["state"])
    return result


def check_in(event, uid, ticket, other):
    site = event.site
    base = {"id": event.id, "entrance": ENTRANCE}
    challenge = site.call(uid, "/api/attendance/issue", base)
    # Avoid the 30-second boundary for this retry test. Only the server can issue the new code.
    remaining = challenge["validUntil"] - challenge["serverTime"]
    if remaining < 5:
        time.sleep(remaining + 0.1)
        challenge = site.call(uid, "/api/attendance/issue", base)
    require(challenge["status"] == "active", "personal code active")
    form = dict(base, mode="personal", code=challenge["code"])
    accepted = site.call("gate", "/api/attendance/verify", form)
    repeated = other.call("gate", "/api/attendance/verify", form)
    require(accepted["status"] == "accepted" and repeated["status"] == "already"
            and accepted["receiptId"] == repeated["receiptId"] == ticket
            and accepted["processed"] == repeated["processed"], "one original check-in, identical retry")
    entries = site.call("gate", "/api/attendance/status", {"id": event.id})["entries"]
    require(entries == [{"entrance": ENTRANCE, "total": 1}], "one arrival counted at this entrance")
    records = site.call("gate", "/api/attendance/lookup", {"id": event.id, "student": uid})["records"]
    require(len(records) == 1 and records[0]["ticket_id"] == ticket and records[0]["method_name"] == "personal"
            and records[0]["processed"] == accepted["processed"], "one matching attendance record")


def verify(site, other):
    require(site.call("club", "/api/state")["mode"] == "本机集成", "disposable local Campus required")
    event, opens = setup(site)
    before = tickets(event)
    require(all(state == "booked" for _, state in before.values()), "all six originally booked")
    host = confirm(event)
    original = assignments(event, host, opens)
    require(tickets(event) == before, "assignment keeps all original tickets")
    print("PASS two pairs and two solos share two PCs across separate rounds with no same-round collision", flush=True)

    uid = SECOND[1]
    check_in(event, uid, before[uid][0], other)
    expected = {**before, uid: (before[uid][0], "in")}
    require(tickets(event) == expected, "only one existing ticket changes from booked to in")
    current = event.status()
    require(current["version"] == host["version"] and assignments(event, current, opens) == original,
            "all six station assignments and receipt IDs survive the original check-in")
    print("PASS personal scan accepted once, cross-node retry already checked in, one arrival, 6 unchanged receipts", flush=True)
