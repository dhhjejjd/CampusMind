"""Check consent and existing services on a new disposable H2 + loopback Tomcat only.

python -B lab/demand195.py             # API, then browser with a clean topic
python -B lab/demand195.py --api-only  # API only
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
from threading import Barrier
from unittest.mock import patch
from urllib import error, parse, request

import help192
import plan_save175 as fixture
from peer193 import tickets
from plan_save175 import require
from rounds188 import Campus, FIRST, SECOND, UI_PAIR
from wishes191 import events


PATH = "/compat/demand"
TOPIC = "literature"
WEB, FIFTH = UI_PAIR
FOUR = FIRST + SECOND
ALL = FOUR + (FIFTH,)
CLUBS = ("club", "club2")


def post(site, uid, action="read", expected=(200,), **fields):
    headers = {"Authorization": "Bearer " + site.tokens[uid]} if uid else {}
    data = parse.urlencode(dict(action=action, **fields), doseq=True).encode("ascii")
    req = request.Request(f"http://127.0.0.1:{site.port}{PATH}", data, headers)
    http = request.build_opener(request.ProxyHandler({}), fixture.NoRedirect())
    try:
        response = http.open(req, timeout=12)
    except error.HTTPError as exc:
        response = exc
    with response:
        require(response.status in expected, f"{action} returned {response.status}, expected {expected}")
        require("no-store" in response.headers.get("Cache-Control", ""), "private response must not be cached")
        body = json.load(response)
        if response.status != 200:
            require(set(body) == {"error"} and body["error"], "failure leaked private data")
            return None
        return body


def register(site, uid, topic=TOPIC, channel="group"):
    return help192.call(site, uid, help192.proposal(topic, channel))["id"]


def withdraw(site, uid, rid):
    help192.call(site, uid, dict(action="withdraw", id=rid))
    post(site, uid, rid=rid, expected=(403,))


def check_services(rows):
    require(isinstance(rows, list) and all(set(e) == {"id", "title", "place", "starts", "reason"}
                                           and e["reason"] for e in rows), "service projection")


def personal(site, uid, rid, action="read", shared=False, topic=TOPIC):
    extra = dict(consent=1) if action == "optin" else {}
    body = post(site, uid, action, rid=rid, **extra)
    require(set(body) == {"rid", "topic", "shared", "solved", "events"}
            and body["rid"] == rid and body["topic"] == topic
            and body["shared"] is shared and body["solved"] is (action == "solve"), "student consent state")
    check_services(body["events"])
    return body


def empty(site):
    for uid in (*CLUBS, "admin"):
        require(post(site, uid) == {"items": []}, "small group disclosed or unrelated needs merged")


def summary(site, uid="club", draft=None, blocked=False):
    body = post(site, uid)
    require(set(body) == {"items"} and len(body["items"]) == 1, "expected exactly one visible group")
    item = body["items"][0]
    keys = {"topic", "title", "band", "snapshot", "events", "blocked"}
    require(item["blocked"] is blocked, "active draft status")
    if draft is not None:
        keys.add("draft")
        require(item.get("draft") == draft, "owner cannot find existing draft")
    require(set(item) == keys and item["topic"] == TOPIC and item["title"] and item["band"] == "5–9 人"
            and isinstance(item["snapshot"], str) and item["snapshot"], "aggregate must hide identities and totals")
    check_services(item["events"])
    return item


def draft(site, item):
    return dict(topic=item["topic"], snapshot=item["snapshot"], place="讲堂群",
                starts=site.now // 60 * 60 + 5 * 86400, capacity=8)


def check_privacy(site):
    ids = {uid: register(site, uid) for uid in ALL}
    fifth = ids[FIFTH]
    for uid in (None, "gate", "operations", "reviewer"):
        post(site, uid, expected=(403,))
    post(site, "club", expected=(400,), topic=TOPIC)
    post(site, FOUR[0], expected=(403,), rid=fifth)
    post(site, FOUR[0], "optin", (403,), rid=fifth, consent=1)
    for consent in (0, [1, 0]):
        post(site, FIFTH, "optin", (400,), rid=fifth, consent=consent)
    post(site, FIFTH, "optin", (400,), rid=fifth)
    personal(site, FIFTH, fifth)
    empty(site)

    # Four consenting people, many duplicate submissions, plus a different topic.
    for uid in FOUR:
        rid = ids[uid]
        require(register(site, uid) == rid, "duplicate study request changed the active ID")
        for _ in range(2):
            personal(site, uid, rid, "optin", True)
    other = register(site, FIFTH, "travel")
    personal(site, FIFTH, other, "optin", True, "travel")
    empty(site)
    withdraw(site, FIFTH, other)
    vague = register(site, FIFTH, "other")
    post(site, FIFTH, "optin", (400,), rid=vague, consent=1)
    withdraw(site, FIFTH, vague)
    peer = register(site, FIFTH, "containment", "peer")
    post(site, FIFTH, "optin", (403,), rid=peer, consent=1)
    withdraw(site, FIFTH, peer)

    personal(site, FIFTH, fifth, "optin", True)
    stale = draft(site, summary(site))
    summary(site, "admin")
    personal(site, FIFTH, fifth, "optout")
    personal(site, FIFTH, fifth)
    empty(site)
    post(site, "club", "draft", (409,), **stale)
    personal(site, FIFTH, fifth, "optin", True)
    withdraw(site, FIFTH, fifth)
    empty(site)
    ids[FIFTH] = register(site, FIFTH)
    require(ids[FIFTH] != fifth, "withdrawn request was reused")
    post(site, FIFTH, "optin", (403,), rid=fifth, consent=1)
    personal(site, FIFTH, ids[FIFTH])
    empty(site)
    personal(site, FIFTH, ids[FIFTH], "optin", True)
    print("PASS four hidden despite duplicates, five visible only by topic and consent, old ID invalid", flush=True)
    return ids


def check_draft(site, before):
    forms = {uid: draft(site, summary(site, uid)) for uid in CLUBS}
    valid = forms["club"]
    post(site, "club2", "draft", (409,), **valid)
    for actor in ("admin", FIFTH):
        post(site, actor, "draft", (403,), **valid)
    for bad in (dict(capacity=1), dict(capacity=31), dict(starts=site.now),
                dict(starts=site.now + 8 * 86400)):
        post(site, "club", "draft", (400,), **dict(valid, **bad))
    require(events(site).keys() == before.keys(), "rejected preparation created an event")
    gate = Barrier(2, timeout=10)

    def submit(uid):
        gate.wait()
        return post(site, uid, "draft", (200, 409), **forms[uid])

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, CLUBS))
    require(results.count(None) == 1, "competing clubs must create just one draft")
    loser = results.index(None)
    owner, foreign = CLUBS[1 - loser], CLUBS[loser]
    result = results[1 - loser]
    require(set(result) == {"event"} and result == post(site, owner, "draft", **forms[owner]),
            "same organizer retry must return original event")
    event = result["event"]
    post(site, owner, "draft", (409,), **dict(forms[owner], capacity=9))
    summary(site, owner, event, blocked=True)
    foreign_view = summary(site, foreign, blocked=True)
    post(site, foreign, "draft", (409,), **draft(site, foreign_view))
    summary(site, "admin", blocked=True)
    after = events(site)
    require(after.keys() - before.keys() == {event}, "partial or duplicate draft")
    row = after[event]
    require(row["owner"] == owner and row["phase"] == "draft" and row["capacity"] == 8
            and row["starts"] == valid["starts"] and row["place"] == valid["place"]
            and all(row[k] == 0 for k in ("booked", "waiting", "offered", "arrived")),
            "unapproved empty event owned by the winning organizer")
    print("PASS simultaneous club submissions 200/409, one owner-only draft and safe replay", flush=True)
    return owner, event


def check_supply(site, ids, owner, event):
    require(not personal(site, FIFTH, ids[FIFTH], shared=True)["events"], "private draft suggested to students")
    for uid, action in ((owner, "submit"), ("admin", "approve")):
        site.call(uid, "/api/" + action, dict(id=event, revision=events(site)[event]["revision"]))
    live = events(site)[event]
    require(live["phase"] == "live", "normal event approval required")
    item = summary(site, owner)
    for rows in (item["events"], personal(site, FIFTH, ids[FIFTH], shared=True)["events"]):
        require(len(rows) == 1 and all(rows[0][k] == live[k] for k in ("id", "starts", "place", "title")),
                "public service not matched to student and organizer")
    existing = events(site)
    post(site, owner, "draft", (409,), **dict(draft(site, item), starts=live["starts"] + 7200))
    require(events(site).keys() == existing.keys(), "existing public service should prevent a duplicate")
    personal(site, FIFTH, ids[FIFTH], "solve")
    require(TOPIC not in help192.active(site, FIFTH), "solved request remained active")
    empty(site)
    for uid in FOUR:
        withdraw(site, uid, ids[uid])
    require(all(not help192.active(site, uid) for uid in ALL), "unfinished API case")
    empty(site)
    print("PASS public service matched before scheduling, duplicate denied, solved request removed", flush=True)


def check_browser(site):
    for uid in FOUR:
        rid = register(site, uid, "boundary")
        personal(site, uid, rid, "optin", True, "boundary")
    rid = register(site, WEB, "boundary")
    require(not personal(site, WEB, rid, topic="boundary")["events"], "browser requires no matched public class")
    empty(site)
    env = {k: v for k, v in os.environ.items() if k.upper() == "CAMPUS_BROWSER"
           or not k.upper().startswith(("CAMPUS_", "AI_", "DASHSCOPE", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
    env.update(CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault))
    subprocess.run(["node", "lab/demand195.cjs"], cwd=fixture.ROOT, env=env, check=True, timeout=180)


def verify(port, vault, browser):
    site = Campus(port, vault)
    original = tickets(site)
    before = events(site)
    wishes = {w["id"] for w in site.call(WEB, "/compat/wishes")}
    ids = check_privacy(site)
    owner, event = check_draft(site, before)
    check_supply(site, ids, owner, event)
    if browser:
        check_browser(site)
    require(tickets(site) == original and {w["id"] for w in site.call(WEB, "/compat/wishes")} == wishes,
            "private demand changed tickets or published a wish")
    print("PASS tickets for all six students and public wish IDs unchanged", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="skip the browser")
    args = parser.parse_args()
    with patch.object(fixture, "checks", lambda port, vault: verify(port, vault, not args.api_only)):
        fixture.isolated()
