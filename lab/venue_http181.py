"""Exercise venue impact on a disposable H2 + WAR only.

python -B lab/venue_http181.py --isolated
CM_H2 and CM_TOMCAT are inherited from plan_save175. No external server mode.
"""
import argparse, os, subprocess
import contextlib
import json
from pathlib import Path
import sys
from unittest.mock import patch
from urllib.parse import urlencode

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_save175 as fixture

require = fixture.require
IMPACT = "/api/venueImpact"


def check_venue(port, credentials):
    require(port not in fixture.BLOCKED and 1024 < port < 65536, "invalid fixture port")
    require(credentials.parent.name.startswith("cm175-"), "temporary fixture required")
    passwords = json.loads(credentials.read_text("utf-8-sig"))
    tokens = {}

    def state():
        data = fixture.call(port, "/api/state", tokens["s001"])[1]
        require(data["mode"] == "本机集成", "expected local teaching profile")
        fields = ("id", "revision", "phase", "place", "starts", "ends", "capacity",
                  "booked", "offered", "waiting", "arrived")
        return sorted(tuple(e[k] for k in fields) for e in data["events"]), data["mine"]

    def impact(uid, event=3, revision=1, codes=(200,), needs="投影"):
        path = IMPACT + "?" + urlencode(dict(id=event, revision=revision, needs=needs))
        return fixture.call(port, path, tokens[uid] if uid else "", expected=codes)[1]

    def preview(uid, form, codes):
        return fixture.call(port, "/api/venuePreview?id=3", tokens[uid], form, codes)[1]

    def inspect(result, event, scope):
        require(result["scope"] == scope and result["eventId"] == event and result["revision"] == 1,
                "event revision or scope mismatch")
        require(result["threshold"] == 10 and result["notes"], "missing privacy policy")
        rows = result["scenarios"]
        require([v["kind"] for v in rows] == ["current", "venue", "venue", "delay"], "four scenarios")
        initial, first, second, delay = rows
        require(initial["place"] == delay["place"] and
                len({v["venueId"] for v in rows[:3]}) == 3, "distinct alternatives required")
        require(all(d["starts"] == initial["starts"] and d["ends"] == initial["ends"]
                    for d in (first, second)), "venue comparison shifted time")
        require(all(delay[key] - initial[key] == 1200 for key in ("starts", "ends")), "wrong delay")
        require(not initial["canPreview"] and not delay["canPreview"], "read-only scenarios")
        require(all(v["impact"] is None for v in rows), "small cohort must be suppressed")
        serialized = json.dumps(result, ensure_ascii=False)
        require(not any(t in serialized for t in ("s001", "s002", "ticket_id", "student", "token")),
                "sensitive detail in response")
        return rows

    try:
        staff = ("gate", "operations", "reviewer")
        for uid in ("club", "club2", "admin", "s001", *staff):
            tokens[uid] = fixture.call(port, "/api/auth/login",
                form={"user": uid, "password": passwords[uid]})[1]["token"]
        baseline = state()
        require({t["event_id"] for t in baseline[1]} == {3}, "unexpected student booking fixture")
        impact(None, codes=(401, 403))
        for uid in ("s001", *staff, "club"):
            impact(uid, codes=(403,))
        impact("club2", event=4, codes=(403,))
        impact("club", event=2, codes=(400,))
        print("PASS guest, student, gate, operations, reviewer, other clubs and draft refused", flush=True)

        owned = inspect(impact("club2"), 3, "owned")
        inspect(impact("club", event=4), 4, "owned")
        campus = inspect(impact("admin"), 3, "campus")
        require(all(not v["canPreview"] for v in campus), "admin cannot initiate host preview")
        require(owned[0]["place"] == "讲堂群", "unexpected original venue")
        choices = [v for v in owned if v["canPreview"] and not v["blockers"]]
        require(len(choices) == 2, "expected two available venues")
        blocked = impact("club2", needs="fixture-missing-device")["scenarios"]
        require(all(v["blockers"] and not v["canPreview"] for v in blocked), "facility check")
        print("PASS owner and admin visibility, no-store, four scenarios, small cohort, facilities", flush=True)

        impact("club2", revision=2, codes=(409,))
        fixture.call(port, IMPACT + "?id=3", tokens["club2"], expected=(400,))
        fixture.call(port, IMPACT + "?revision=1", tokens["club2"], expected=(400,))
        choice = choices[0]
        form = dict(venue=choice["venueId"], venueVersion=choice["venueVersion"], revision=1, needs="投影")
        for actor in ("admin", "s001", "club"):
            preview(actor, form, (403,))
        preview("club2", dict(form, revision=2), (409,))
        preview("club2", dict(form, venueVersion=form["venueVersion"] + 1), (409,))
        preview("club2", dict(venue=form["venue"], revision=1), (409,))
        require(state() == baseline, "read or rejected preview changed event or ticket")
        accepted = preview("club2", form, (200,))
        require(accepted["place"] == choice["place"] and accepted["preview"] and accepted["affected"] == 2,
                "incorrect owner preview")
        require(state() == baseline, "preview alone changed event or ticket")
        print("PASS missing 400, stale/partial 409, owner-only preview, event and ticket unchanged", flush=True)
        if os.environ.get("CM_VENUE_LIVE") == "1":
            subprocess.run(["node","lab/venue_live181.cjs"],check=True,timeout=75,
                env=dict(os.environ,CAMPUS_FIXTURE_PORT=str(port),CAMPUS_UI_ACCOUNTS=str(credentials)))
            require(state() == baseline, "application wrote before approval")
            def batches():
                return [x for x in fixture.call(port, "/api/state", tokens["admin"])[1]["changes"] if x["event_id"]==3]
            pending = [x for x in batches() if x["status"]=="pending"]
            require(len(pending)==1, "one application")
            batch=pending[0]["id"]
            for attempt in range(2):
                fixture.call(port,"/api/venueApprove?id=3",tokens["admin"],dict(batch=batch))
            require(len([x for x in batches() if x["status"]=="approved"])==1, "approval count")
            roster=fixture.call(port,"/api/venueRoster?"+urlencode(dict(id=3,batch=batch)),tokens["admin"])[1]
            require(len(roster)==len({r["student"] for r in roster})==2, "deduplicated receipts")
            updated=state()
            require(updated[1]==[dict(t,revision=2) for t in baseline[1]], "ticket fields beyond event version changed")
            require(next(e for e in updated[0] if e[0]==3)[1:4]==(2,"live",pending[0]["new_place"]), "approved venue or tickets")
            tasks=fixture.call(port,"/api/state",tokens["s001"])[1]["moveTasks"]
            require(len(tasks)==1 and tasks[0]["place"]==pending[0]["new_place"], "one matching student task")
            for attempt in range(2):
                fixture.call(port,"/api/ack?id=3",tokens["s001"],dict(notice=tasks[0]["notice"]))
                fixture.call(port,"/api/venueRemind?id=3",tokens["admin"],dict(batch=batch))
            done=next(x for x in batches() if x["id"]==batch)
            require((done["recipients"],done["acknowledged"],done["reminded"])==(2,1,1), "receipt counts")
            require(not fixture.call(port,"/api/state",tokens["s001"])[1]["moveTasks"], "task remained after ack")
            print("PASS approval twice, 2 receipts, stable ticket identity, 1 ack and 1 reminder after retries",flush=True)
    finally:
        for token in tokens.values():
            with contextlib.suppress(Exception):
                fixture.call(port, "/api/auth/logout", token, {})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated", action="store_true", help="only mode, also default")
    parser.parse_args()
    # Reuse the fixture's response Cache-Control assertion and its child-process cleanup.
    with patch.object(fixture, "checks", check_venue), patch.object(fixture, "PLAN", IMPACT):
        fixture.isolated()
