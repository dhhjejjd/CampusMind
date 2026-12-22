"""Private study help on disposable loopback Tomcat + H2 only.

python -B lab/help192.py             # API and fresh browser accounts
python -B lab/help192.py --api-only  # API only
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
from threading import Barrier
from unittest.mock import patch
from urllib import error, parse, request
from uuid import uuid4

import plan_save175 as fixture
from plan_save175 import require
from rounds188 import Campus, FIRST, OTHER_STAFF, UI_PAIR


PATH = "/study-help.jsp"
A, B = FIRST
MARKER = "合成私题" + uuid4().hex
DIAGNOSIS = dict(action="diagnose", text="课程结束后立即值班，时间冲突吗？" + MARKER, consent=1)
TOPICS = {"boundary", "containment", "travel", "literature", "other"}


def call(site, uid, form=None, expected=(200,), *, grant=None, owner=None):
    headers = {"Authorization": "Bearer " + site.tokens[uid]} if uid else {}
    if owner is not None:
        headers['X-Study-Account'] = parse.quote(owner)
    if grant is not None:
        headers["X-Campus-Grant"] = grant
    data = None if form is None else parse.urlencode(form, doseq=True).encode("ascii")
    req = request.Request(f"http://127.0.0.1:{site.port}{PATH}", data, headers)
    http = request.build_opener(request.ProxyHandler({}), fixture.NoRedirect())
    try:
        response = http.open(req, timeout=12)
    except error.HTTPError as exc:
        response = exc
    with response:
        label = "read" if form is None else form["action"]
        require(response.status in expected, f"{label} got {response.status}, expected {expected}")
        require("no-store" in response.headers.get("Cache-Control", ""), "private response must not be cached")
        require(response.headers.get("Pragma") == "no-cache", "private response must set pragma")
        require(response.headers.get("Vary") == "Authorization", "private response must vary by identity")
        body = json.load(response)
        if response.status != 200:
            require(set(body) == {"error"} and body["error"] and MARKER not in str(body),
                    "expected a redacted error")
        return body


def proposal(topic="boundary", channel="peer"):
    return dict(action="request", id=str(uuid4()), topic=topic, channel=channel, consent=1)


def active(site, uid):
    result = call(site, uid)
    require(set(result) == {"now", "items"} and isinstance(result["items"], list), "active help envelope")
    items = {}
    for row in result["items"]:
        require(set(row) == {"id", "topic", "channel", "created", "expires"}, "private fields in history")
        require(row["topic"] in TOPICS and row["topic"] not in items and row["channel"] in ("peer", "group"),
                "unexpected topic, duplicate, or channel")
        require(site.now <= row["created"] <= result["now"] < row["expires"]
                and row["expires"] - row["created"] == 7 * 86400, "server-clock validity window")
        items[row["topic"]] = row
    return items


def check_consent(site):
    valid = proposal()
    for form in (None, valid, DIAGNOSIS):
        call(site, None, form, (401, 403))
        for uid in ("club", *OTHER_STAFF):
            call(site, uid, form, (403,))
    # Even an empty delegation header is outside the personal-account contract.
    call(site, A, grant="", expected=(403,))
    for form in (DIAGNOSIS, valid):
        call(site, A, {k: v for k, v in form.items() if k != "consent"}, (400,))
        call(site, A, dict(form, consent=0), (400,))
        call(site, A, dict(form, consent=[1, 0]), (400,))
    for text in ("", "题" * 501):
        call(site, A, dict(DIAGNOSIS, text=text), (400,))
    for extra in (dict(id="invalid"), dict(topic="fake"), dict(channel="public"),
                  dict(text=MARKER), dict(student=B)):
        call(site, A, dict(valid, **extra), (400,))
    for text in (DIAGNOSIS["text"], "题" * 500):
        result = call(site, A, dict(DIAGNOSIS, text=text))
        require(set(result) == {"mode", "topic", "question", "evidence"}
                and result["mode"] == "manual" and result["topic"] == "other"
                and result["question"] and result["evidence"] == "" and MARKER not in str(result),
                "unconfigured model must allow manual choice")
    require(not active(site, A) and not active(site, B), "diagnosis or invalid requests created demand")
    print("PASS role and consent checks, input limits, model offline, no demand before confirmation", flush=True)


def check_lifecycle(site):
    # Two tabs independently submit the same need. Neither should extend the other tab's expiry.
    forms = [proposal(), proposal()]
    barrier = Barrier(2)

    def submit(form):
        barrier.wait(timeout=10)
        return call(site, A, form)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(submit, forms)
    require(first == second and first["id"] in {x["id"] for x in forms}, "race must yield one stored id")
    original = next(x for x in forms if x["id"] == first["id"])
    require(first == call(site, A, original) == call(site, A, proposal())
            and first["channel"] == "peer" and active(site, A) == {"boundary": first},
            "same and different id retries must preserve one record")
    change = proposal(channel="group")
    call(site, A, change, (409,))
    call(site, A, dict(original, topic="travel"), (409,))
    withdraw = dict(action="withdraw", id=first["id"])
    call(site, B, withdraw, (403,))
    call(site, "admin", withdraw, (403,))
    call(site, A, dict(withdraw, id=str(uuid4())), (403,))
    require(not active(site, B) and active(site, A) == {"boundary": first}, "cross-account isolation")
    other = call(site, B, proposal())
    require(other["id"] != first["id"] and active(site, B) == {"boundary": other}, "deduplicate per person")
    print("PASS concurrent and sequential deduplication, channel conflict, foreign and unknown withdrawal", flush=True)

    expected = {"boundary": first}
    for topic in sorted(TOPICS - {"boundary"}):
        form = proposal(topic, "group")
        row = call(site, A, form)
        require(all(form[k] == row[k] for k in ("id", "topic", "channel")), "topic and channel round-trip")
        expected[topic] = row
    require(active(site, A) == expected, "distinct difficulties must remain distinct")
    require(call(site, A, withdraw) == {"ok": True}, "withdrawal acknowledgement")
    for form in forms:
        call(site, A, form, (409,))
    del expected["boundary"]
    require(active(site, A) == expected and active(site, B) == {"boundary": other},
            "withdrawal and stale retry must preserve unrelated records")
    new = proposal(channel="group")
    replacement = call(site, A, new)
    require(replacement["id"] == new["id"] and replacement["channel"] == "group", "new consent after withdrawal")
    call(site, A, original, (409,))
    require(active(site, A) == dict(expected, boundary=replacement), "stale retries must not replace new consent")
    print("PASS five independent topics, selective withdrawal, stale retry, fresh consent", flush=True)


def unrelated(site):
    state = site.call(A, "/api/state")
    wishes = site.call(A, "/wishes.jsp")
    return (sorted((t["ticket_id"], t["event_id"], t["state"], t["expires"]) for t in state["mine"]),
            sorted(w["id"] for w in wishes))


def check_browser(site):
    require(all(not active(site, uid) for uid in UI_PAIR), "expected unused browser accounts")
    env = {k: v for k, v in os.environ.items() if k.upper() == "CAMPUS_BROWSER"
           or not k.upper().startswith(("CAMPUS_", "AI_", "DASHSCOPE", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
    env.update(CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault))
    subprocess.run(["node", "lab/help192.cjs"], cwd=fixture.ROOT, check=True, timeout=180, env=env)


def check_continuation(site):
    # Two independent logins in the disposable teaching environment. No physical phone.
    second = fixture.call(site.port, "/api/auth/login", form={
        "user": A, "password": json.loads(site.vault.read_text("utf-8-sig"))[A]})[1]["token"]
    require(second != site.tokens[A], "independent logins required")
    state = site.call(A, "/api/state")
    event = next(e for e in state["events"] if e["id"] == 1)
    initial = site.call(A, fixture.PLAN)
    now = state["updated"] // 1000
    form = dict(ids=event["id"], versions=event["revision"], revision=initial["revision"],
                expectedOwner=A, journey=f"today|下午|阅读||walk|{now}")
    receipt = site.call(A, fixture.PLAN, form)
    require(receipt["owner"] == A and receipt["journey"]["expires"] <= event["starts"], "bad continuation")
    latest = fixture.call(site.port, fixture.PLAN+"?review=1", second)[1]
    require(latest["owner"] == A and latest["journey"] == receipt["journey"], "second session mismatch")
    fixture.call(site.port, fixture.PLAN, site.tokens[B], form, (409,))
    fixture.call(site.port, fixture.PLAN, second, form, (409,))
    # Exercise both adapters with the current revision. A stale request alone
    # could hide a missing validation check behind an unrelated 409.
    rev = latest["revision"]
    for endpoint in (fixture.PLAN, "/personal-plan.jsp"):
        for payload in ({"revision": rev, "gap": 8}, {"revision": rev, "ids": " "},
                        [("revision", rev), ("ids", ""), ("ids", event["id"])]):
            fixture.call(site.port, endpoint, second, payload, (400,))
            for check in (site.call(A, fixture.PLAN),
                          fixture.call(site.port, "/personal-plan.jsp", second)[1]):
                for field in ("saved", "journey", "revision", "owner", "gap", "avoidSteps", "lockedIds"):
                    require(check[field] == receipt[field], "rejected save changed " + field)
    print("PASS web and mobile endpoints: six rejected writes retained saved state", flush=True)
    cleared = fixture.call(site.port, fixture.PLAN, second, dict(ids="",revision=latest["revision"]))[1]
    for result in (cleared, site.call(A, fixture.PLAN),
                   fixture.call(site.port, "/personal-plan.jsp", second)[1]):
        require("journey" not in result and not result["saved"] and not result["lockedIds"]
                and result["revision"] == rev + 1 and result["owner"] == A, "clear not synchronized")
    print("PASS two logins: journey round-trip, stale version, switched account, clear", flush=True)


def check_memory(site):
    query = dict(action="memory")
    call(site, A, query, (403,))
    call(site, B, query, (403,), owner=A)
    issue = call(site, A, dict(action="variant", key="travel"), owner=A)
    write = dict(action="remember", key="travel", choice="2", revision=issue["revision"])
    call(site, B, write, (403,), owner=A)
    call(site, B, write, (409,), owner=B)
    saved = call(site, A, write, owner=A)
    call(site, A, write, (409,), owner=A)
    require(not call(site, B, query, owner=B)["items"], "foreign notebook")
    record, = call(site, A, query, owner=A)["items"]
    require(set(record) == {"concept","reviewed","due_at","stage"} and record["concept"] == "travel",
            "unexpected review metadata")
    both = call(site, A, dict(action="remember", key="or", choice="2", revision=saved["revision"]), owner=A)
    remove = dict(action="forgetOne", key="or", revision=both["revision"])
    call(site, A, remove, (403,))
    call(site, B, remove, (403,), owner=A)
    original = call(site, A, query, owner=A)
    require(original["items"] == both["items"] and original["revision"] == both["revision"],
            "denied removal changed notebook")
    require({item["concept"] for item in original["items"]} == {"travel", "or"}, "missing concept")
    kept = call(site, A, remove, owner=A)
    require(kept["items"] == [record], "single delete changed another review")
    call(site, A, remove, (409,), owner=A)
    again = call(site, A, dict(remove, revision=kept["revision"]), owner=A)
    require(again["revision"] == kept["revision"] and again["items"] == [record], "retry mutated notebook")
    cleared = call(site, A, dict(action="forget", revision=kept["revision"]), owner=A)
    require(not cleared["items"], "clear failed")
    call(site, A, write, (409,), owner=A)
    print("PASS account-bound notebook, replay rejection, clear and stale write", flush=True)


def verify(port, vault, browser):
    site = Campus(port, vault)
    before = unrelated(site)
    check_consent(site)
    check_memory(site)
    check_continuation(site)
    check_lifecycle(site)
    require(unrelated(site) == before, "private help changed tickets or published a wish")
    print("PASS student's ticket history and public wish IDs unchanged", flush=True)
    if browser:
        check_browser(site)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="skip the browser case")
    options = parser.parse_args()
    with patch.object(fixture, "checks", lambda port, vault: verify(port, vault, not options.api_only)):
        fixture.isolated()
