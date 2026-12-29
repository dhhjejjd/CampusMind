"""Exercise two independent review scenarios on a disposable H2 service."""
import argparse
import contextlib
import datetime as dt
import json
import time
from urllib.parse import urlencode
from unittest.mock import patch

import plan_save175 as fixture


def review_venue(get, event, revision):
    # Limit the ranked list to projection rooms in the reviewed venue catalogue.
    query = urlencode({"id": event, "revision": revision, "needs": "投影"})
    options = get("/api/venueImpact?" + query)["scenarios"]
    profile = fixture.ROOT / "android/assets/profiles/blind-review.json"
    aliases = json.loads(profile.read_text("utf8"))["venueAliases"]
    for option in options:
        if option["canPreview"] and not option["blockers"] and option["place"] in aliases:
            return option["place"]
    raise AssertionError("No available venue with a review alias")


def prepare(call, student, title, start):
    """Create a booked activity and an approved, unanswered venue change."""
    draft = dict(title=title, place="讲堂群", capacity=12, starts=start,
                 ends=start + 3600, deadline=start - 3600)
    event = call("club", "/api/create", draft)["id"]

    def current():
        return next(e for e in call("club", "/api/state")["events"] if e["id"] == event)

    for actor, endpoint in (("club", "submit"), ("admin", "approve")):
        call(actor, "/api/" + endpoint, dict(id=event, revision=current()["revision"]))
    fixture.require(call(student, "/api/join", {"id": event})["ticketState"] == "booked", "booking")
    revision = current()["revision"]
    place = review_venue(lambda path: call("club", path), event, revision)
    call("club", f"/api/venueRequest?id={event}", {"place": place})
    change = next(c for c in call("admin", "/api/state")["changes"] if c["event_id"] == event)
    call("admin", f"/api/venueApprove?id={event}", {"batch": change["id"]})
    state = call(student, "/api/state")
    task = next(m for m in state["moveTasks"] if m["event_id"] == event)
    fixture.require(task["batch"] == change["id"] and task["place"] == place
                    and task["starts"] == start and task["revision"] == revision + 1, "review task")
    return task


def check(port, vault, window_end):
    fixture.require(port not in fixture.BLOCKED and vault.parent.name.startswith("cm175-"), "fixture only")
    accounts = json.loads(vault.read_text("utf-8-sig"))
    sessions = {}

    def call(user, path, body=None):
        return fixture.call(port, path, sessions[user], body)[1]

    try:
        for user in ("club", "admin", "s001", "s002"):
            sessions[user] = fixture.call(port, "/api/auth/login",
                form={"user": user, "password": accounts[user]})[1]["token"]
        fixture.require(call("admin", "/api/state")["mode"] == "本机集成", "local only")
        first = prepare(call, "s001", "影像工作坊 · A", window_end + 86400)
        second = prepare(call, "s002", "影像工作坊 · B", window_end + 93600)
        fixture.require(first["event_id"] != second["event_id"] and first["batch"] != second["batch"],
                        "separate events and batches")
        for student, task in (("s001", first), ("s002", second)):
            state = call(student, "/api/state")
            fixture.require(state["moveTasks"] == [task] and not state["moveReceipts"], "isolated pending task")
        fields = {name: first[name] for name in ("notice", "ticket_id", "revision", "batch")}
        call("s001", "/api/ack", dict(fields, id=first["event_id"], choice="ack"))
        state = call("s001", "/api/state")
        fixture.require(not state["moveTasks"] and len(state["moveReceipts"]) == 1
                        and state["moveReceipts"][0]["choice"] == "ack", "group A receipt")
        other = call("s002", "/api/state")
        fixture.require(other["moveTasks"] == [second] and not other["moveReceipts"], "group B untouched")
        print("PASS independent review events, window validity, A confirmed and B still pending")

        # Replenish a consumed scenario with a new event, preserving its original receipt.
        replacement = prepare(call, "s001", "影像工作坊 · A 备用场次", window_end + 100800)
        refreshed = call("s001", "/api/state")
        fixture.require(refreshed["moveTasks"] == [replacement]
                        and refreshed["moveReceipts"] == state["moveReceipts"], "group A replenishment")
        other = call("s002", "/api/state")
        fixture.require(other["moveTasks"] == [second] and not other["moveReceipts"], "group B unchanged")
        print("PASS group A replacement retains the original receipt and leaves group B pending")
    finally:
        for token in sessions.values():
            with contextlib.suppress(Exception):
                fixture.call(port, "/api/auth/logout", token, {})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", help="Review window end, ISO 8601 with timezone")
    args = parser.parse_args()
    window_end = int(time.time()) + 7 * 86400
    if args.until:
        try:
            end = dt.datetime.fromisoformat(args.until)
        except ValueError:
            parser.error("Invalid window end")
        if end.tzinfo is None or end.timestamp() <= time.time():
            parser.error("A future date with timezone is required")
        window_end = int(end.timestamp())
    with patch.object(fixture, "checks", lambda port, vault: check(port, vault, window_end)):
        fixture.isolated()


if __name__ == "__main__":
    main()
