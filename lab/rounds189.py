"""Round confirmation and private receipts, only on a disposable local Tomcat + H2.

python -B lab/rounds189.py              # API and browser
python -B lab/rounds189.py --api-only   # API only
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import threading
import time
from unittest.mock import patch
from uuid import UUID, uuid4

import plan_save175 as fixture
from plan_save175 import require
from rounds188 import Campus, Event, FIRST, SECOND, UI_PAIR, OTHER_STAFF, DEVICES


COMMON = set(("eventId stage now starts ends planId split replyUntil checkinStart checkinStop confirmedAt").split())
HOST_FIELDS = COMMON | set("devices revision agreeCount invitedCount version desks extra deviceKeys receiptCount".split())
OWN_FIELDS = COMMON | {"choice", "round", "deviceKey", "receiptId"}
RECEIPT_FIELDS = {"confirmedAt", "deviceKey", "receiptId", "receiptCount"}


def command(event, plan, action="confirm"):
    return {"eventId": event.id, "action": action, "planId": plan["planId"], "version": plan["version"]}


def check_window(status, window):
    require((status["checkinStart"], status["checkinStop"]) == window, "original check-in window")


def window_for(event):
    rule = event.site.call("club", "/api/attendance/status", {"id": event.id})
    return rule["startAt"], rule["stopAt"]


def change_window(event, mode="personal", revision=0):
    rule = {"id": event.id, "mode": mode, "entrance": "北入口", "revision": revision,
            "register": 0, "show": event.start - 600, "start": event.start - 300, "stop": event.end}
    require(event.site.call("club", "/api/attendance/configure", rule)["status"] == "saved", "save rule")
    require(window_for(event) == (rule["start"], rule["stop"]), "read back rule")


def ready_plan(event, seconds=3600, test_pending=False):
    invitation = event.invite(seconds)
    pending = event.send("club", invitation)
    require(pending["stage"] == "pending" and pending["agreeCount"] == 0, "no implied consent")
    leader, partner = event.students[2:]
    if test_pending:
        before = event.notices()
        event.send("club", command(event, pending), 409)
        event.vote("club", pending, expected=403)
        event.vote(FIRST[0], pending, expected=403)
        event.send(leader, {"eventId": event.id, "action": "agree", "planId": pending["planId"],
                            "uid": partner}, 400)
    event.vote(leader, pending)
    if test_pending:
        partial = event.status()
        require(partial["agreeCount"] == 1 and partial["stage"] == "pending", "one individual agreement")
        event.send("club", command(event, partial), 409)
        require(event.status(partner)["choice"] == "pending" and event.notices() == before,
                "no proxy consent or premature notifications")
    event.vote(partner, pending)
    ready = event.status()
    require(ready["stage"] == "ready" and ready["agreeCount"] == ready["invitedCount"] == 2
            and ready["planId"] == pending["planId"] and ready["split"] == invitation["split"], "two agreements")
    require(RECEIPT_FIELDS.isdisjoint(ready), "unconfirmed plan must not produce receipts")
    return ready


def count_new(event, before, expected):
    after = event.notices()
    require(all(old <= new for old, new in zip(before, after)), "existing notices preserved")
    require([len(new - old) for old, new in zip(before, after)] == expected, "notice count per participant")
    return after


def receipts(event, host, window):
    """Only compare receipt identifiers in memory. No credentials, raw responses or IDs in output."""
    require(host["stage"] == "confirmed" and set(host) == HOST_FIELDS, "aggregate-only organizer view")
    require(host["receiptCount"] == 4 and host["agreeCount"] == host["invitedCount"] == 2
            and host["deviceKeys"] == DEVICES and host["desks"] == host["extra"] == 1, "one shared station")
    require(0 < host["confirmedAt"] <= host["now"] and host["eventId"] == event.id, "server confirmation time")
    require((host["starts"], host["ends"]) == (event.start, event.end), "event window remains intact")
    check_window(host, window)
    require(window_for(event) == window, "check-in policy unchanged")
    individual = []
    for i, uid in enumerate(event.students):
        mine = event.status(uid)
        require(set(mine) == OWN_FIELDS and all(mine[k] == host[k] for k in COMMON - {"now"}),
                "receipt must match the same event, plan and confirmation")
        require(mine["round"] == i // 2 + 1 and mine["choice"] == ("kept" if i < 2 else "agree")
                and mine["deviceKey"] == DEVICES[0], "pair assignment and personal reply")
        receipt = mine["receiptId"]
        require(isinstance(receipt, str) and str(UUID(receipt)) == receipt and receipt != host["planId"],
                "opaque personal receipt")
        individual.append(receipt)
    require(len(set(individual)) == 4, "distinct receipt per original ticket")
    return individual


def no_receipts(event, stage, cancelled=None):
    for uid in ("club", *event.students):
        row = event.status(uid)
        require(row["stage"] == ("none" if uid == cancelled else stage), "stale or cancelled projection")
        require(RECEIPT_FIELDS.isdisjoint(row), "withdraw invalid receipts from all projections")
        if uid == cancelled:
            require(set(row) == {"eventId", "stage", "now"}, "no private details after cancellation")


def check_confirmation(site):
    event = Event(site, 21)
    change_window(event)
    window = window_for(event)
    ready = ready_plan(event, test_pending=True)
    check_window(ready, window)
    for uid in SECOND:
        student = event.status(uid)
        check_window(student, window)
        require(RECEIPT_FIELDS.isdisjoint(student), "no early personal receipt")
    before = event.notices()
    form = command(event, ready)
    for uid in (*OTHER_STAFF, *event.students):
        event.send(uid, form, 403)
    event.send("club", dict(form, uid=SECOND[1]), 400)
    event.send("club", dict(form, version=0), 400)
    event.send("club", dict(form, planId=str(uuid4())), 409)
    event.send("club", dict(form, version=ready["version"] - 1), 409)
    latest = event.status()
    require(latest["stage"] == "ready" and latest["version"] == ready["version"]
            and event.notices() == before, "refused confirmations have no side effects")

    barrier = threading.Barrier(2, timeout=10)

    def submit(_):
        barrier.wait()
        return event.send("club", form)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, duplicate = pool.map(submit, range(2))
    require(first["planId"] == ready["planId"] and first["version"] == ready["version"] + 1, "single transition")
    ids = receipts(event, first, window)
    after = count_new(event, before, [1, 1, 1, 1])
    for replay in (duplicate, event.send("club", form), event.status()):
        require({k: v for k, v in replay.items() if k != "now"} ==
                {k: v for k, v in first.items() if k != "now"}, "retries must return original confirmation")
    event.send("club", command(event, first, "withdraw"), 409)
    event.vote(SECOND[0], first, "decline", 409)
    require(receipts(event, event.status(), window) == ids, "same personal identifiers after replay")
    require(event.notices() == after and event.facts() == event.original, "no duplicate notice or original change")
    print("PASS individual consent, owner and version guards, concurrent confirmation, 4 stable private receipts",
          flush=True)

    site.call(SECOND[1], "/api/join", {"id": event.id})
    require(site.call(UI_PAIR[1], "/api/join", {"id": event.id})["ticketState"] == "waiting", "waitlist only")
    site.call(UI_PAIR[1], "/api/cancel", {"id": event.id})
    require(receipts(event, event.status(), window) == ids, "duplicate join and pure waitlist preserve assignments")
    # Only the synthetic team member cancels through the original ticket API.
    uid, ticket = SECOND[1], event.original[0][-1]
    site.call(uid, "/api/cancel", {"id": event.id, "actionVersion": ticket["actionVersion"],
              "ticketId": ticket["ticket_id"], "ticketState": ticket["state"],
              "expires": ticket["expires"], "revision": ticket["revision"]})
    require(all(t["event_id"] != event.id for t in site.call(uid, "/api/state")["mine"]), "ticket cancelled")
    no_receipts(event, "stale", cancelled=uid)
    print("PASS ticket cancellation hides all prior receipts and the former participant's plan", flush=True)


def reschedule(event, device):
    body = {"venue": "文理楼", "starts": event.start, "ends": event.end, "revision": event.revision,
            "resources": [{"kind": "device", "key": key} for key in (device, "投影仪-01")]}
    event.site.api("admin", event.path + "/schedule", body, method="PUT")
    current = event.status()
    require(current["devices"] == [device] and current["revision"] == event.revision + 1, "new schedule version")
    event.revision = current["revision"]


def blocked(event, ready, stage):
    before = event.notices()
    event.send("club", command(event, ready), 409)
    result = event.status()
    require(result["stage"] == stage and result["version"] == ready["version"], "rejected confirmation")
    require(RECEIPT_FIELDS.isdisjoint(result) and event.notices() == before, "no notices or receipts on conflict")


def check_revalidation(site):
    event = Event(site, 22)
    short = ready_plan(event, seconds=5)
    deadline = time.monotonic() + 10
    state = short
    while state["now"] < short["replyUntil"]:
        require(time.monotonic() < deadline, "server time did not advance")
        time.sleep(1)
        state = event.status()
    blocked(event, short, "expired")

    # Even a transient queue change invalidates an old proposal.
    waiting = ready_plan(event)
    extra = UI_PAIR[0]
    require(site.call(extra, "/api/join", {"id": event.id})["ticketState"] == "waiting", "extra waiting ticket")
    blocked(event, waiting, "stale")
    site.call(extra, "/api/cancel", {"id": event.id})
    blocked(event, waiting, "stale")
    require(event.facts() == event.original, "original tickets after waiting list change")

    active = ready_plan(event)
    change_window(event, mode="closed")
    blocked(event, active, "stale")
    closed = ready_plan(event)
    require(bool(closed.get("confirmIssue")), "explain why closed check-in prevents confirmation")
    blocked(event, closed, "ready")
    change_window(event, revision=1)
    blocked(event, closed, "stale")

    reserved = ready_plan(event)
    reschedule(event, "PC-02")
    blocked(event, reserved, "stale")
    reschedule(event, "PC-01")
    blocked(event, reserved, "stale")
    print("PASS confirmation stops at timeout, ticket change, closed check-in, rule or reservation revision",
          flush=True)

    # Devices and dates may look identical again, but an old receipt must never come back.
    final = ready_plan(event)
    window = window_for(event)
    before = event.facts()
    confirmed = event.send("club", command(event, final))
    receipts(event, confirmed, window)
    require(event.facts() == before, "fresh approval preserves rescheduled event and original tickets")
    reschedule(event, "PC-02")
    no_receipts(event, "stale")
    reschedule(event, "PC-01")
    no_receipts(event, "stale")
    print("PASS station replacement hides all receipts even after the original device is restored", flush=True)


def check_revival(site):
    event = Event(site, 24, capacity=5)
    ready = ready_plan(event)
    current = event.send("club", command(event, ready))
    receipts(event, current, window_for(event))
    extra = UI_PAIR[0]
    require(site.call(extra, "/api/join", {"id": event.id})["ticketState"] == "booked", "new formal seat")
    no_receipts(event, "stale")
    site.call(extra, "/api/cancel", {"id": event.id})
    no_receipts(event, "stale")
    require(event.facts() == event.original, "original roster restored")
    print("PASS issued receipts stay invalid after a fifth ticket is booked then cancelled", flush=True)


def check_browser(site):
    event = Event(site, 23, UI_PAIR)
    rule = {"id": event.id, "mode": "personal", "entrance": "北入口", "revision": 0,
            "register": 0, "show": event.start, "start": event.start, "stop": event.start + 900}
    require(site.call("club", "/api/attendance/configure", rule)["status"] == "saved", "shorter check-in")
    event.invite()  # Verify proposal order without sending a request to the invitation endpoint.
    before, window = event.notices(), window_for(event)
    env = {k: v for k, v in os.environ.items() if k.upper() == "CAMPUS_BROWSER"
           or not k.upper().startswith(("CAMPUS_", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
    env.update(CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault), CM_EVENT_ID=str(event.id))
    subprocess.run(["node", "lab/rounds189.cjs"], cwd=fixture.ROOT, check=True, timeout=180, env=env)
    receipts(event, event.status(), window)
    count_new(event, before, [1, 1, 2, 2])
    require(event.facts() == event.original, "browser preserved all ticket, team and schedule data")
    print("PASS browser confirmed plan reconciled with 4 receipts, 2 invitations and 4 confirmation notices",
          flush=True)


def verify(port, vault, browser=True):
    site = Campus(port, vault)
    check_confirmation(site)
    check_revalidation(site)
    check_revival(site)
    if browser:
        check_browser(site)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="skip the browser case")
    options = parser.parse_args()
    with patch.object(fixture, "checks", lambda port, vault: verify(port, vault, not options.api_only)):
        fixture.isolated()
