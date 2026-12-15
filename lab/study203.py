"""Exercise receipts, one-change retests, blind review and retractable hints on disposable H2.

python -B lab/study203.py             # HTTP and browser
python -B lab/study203.py --api-only  # HTTP only

Never accepts an external target. Only synthetic slot and first-answer timestamps move.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
from urllib import request, error, parse
from unittest.mock import patch
from uuid import uuid4

import mobile197
import peer193 as peer
import plan_save175 as fixture
import study194 as old
from plan_save175 import require
from rounds188 import Campus, OTHER_STAFF
from study194 import A, B, MENTOR, WEB, OUTSIDER


def send(site, uid, action, status=200, **fields):
    form = dict(action=action, **fields)
    headers = {"Authorization": "Bearer " + site.tokens[uid]} if uid else {}
    req = request.Request(f"http://127.0.0.1:{site.port}{old.PATH}",
                          parse.urlencode(form, doseq=True).encode("ascii"), headers)
    try:
        response = request.build_opener(request.ProxyHandler({}), fixture.NoRedirect()).open(req, timeout=12)
    except error.HTTPError as exc:
        response = exc
    with response:
        require(response.status in ((status,) if isinstance(status, int) else status),
                f"{action} returned {response.status}, expected {status}")
        require("no-store" in response.headers.get("Cache-Control", ""), "private response must not be cached")
        value = json.load(response)
        if response.status != 200:
            require(set(value) == {"error"}, "error leaked data")
            return None
        return value


def lessons(site, contexts):
    ctx = contexts[A]
    for uid in [None, OUTSIDER, B, "club", *OTHER_STAFF]:
        send(site, uid, "read", 403, details=1, **ctx)
    for uid in [A, MENTOR, "club", "reviewer", "gate", "operations"]:
        send(site, uid, "review", 403)
    send(site, MENTOR, "checkin", 403, **ctx)
    send(site, A, "receipt", 409, heard=1, self="clear", **ctx)
    for who in (MENTOR, A):
        old.post(site, who, ctx, "say", id=str(uuid4()), choice=0)
    initial = send(site, A, "read", details=1, **ctx)["receipt"]
    require(initial == dict(present=False, heard=False, self="none", solved=None, canHear=True),
            "chat is not check-in, listening, self-assessment or a score")
    for _ in range(2):
        signed = send(site, A, "checkin", **ctx)["receipt"]
        require(signed == dict(initial, present=True), "check-in must be independent and replayable")
    send(site, A, "receipt", 400, heard=1, self="clear", solved=2, **ctx)
    seen = send(site, A, "receipt", heard=1, self="unsure", **ctx)["receipt"]
    require(seen == dict(signed, heard=True, self="unsure"), "receipt fields mixed")
    test = send(site, A, "finish", details=1, **ctx)["test"]
    require(not test["changes"] and not test["appeals"] and "result" not in test, "premature solution")
    appeal = dict(id=test["id"], index=0, reason="wrong", round=1)
    send(site, A, "appeal", 409, **ctx, **appeal)
    form = old.answers(test, *map(old.solve, test["questions"]))
    form["a"] = (form["a"] + 1) % 3
    answered = send(site, A, "answer", details=1, **ctx, **form)
    require(answered["receipt"] == dict(seen, solved=1), "independent first score")
    send(site, A, "answer", 409, **ctx, **dict(form, a=(form["a"]+1) % 3))
    send(site, A, "answer", 409, **ctx, **dict(form, round=2))
    send(site, A, "appeal", 409, **ctx, **dict(appeal, round=2))
    send(site, B, "appeal", 403, **ctx, **appeal)
    for _ in range(2):
        case = send(site, A, "appeal", **ctx, **appeal)["test"]
        require(case["appeals"] == [dict(index=0, round=1, reason="wrong", state="pending")], "appeal replay")
    send(site, A, "appeal", 409, **ctx, **dict(appeal, reason="unclear"))
    tutor = send(site, MENTOR, "read", details=1, **ctx)
    require(set(tutor) == {"now", "topic", "mentor", "window", "starts", "prompts", "options", "lines"}
            and A not in str(tutor) and test["id"] not in str(tutor), "tutor got a receipt, identity or answers")
    review = send(site, "admin", "review")
    require(len(review["cases"]) == 1 and not review["hints"], "unexpected review queue")
    item = review["cases"][0]
    require(set(item) == {"id", "topic", "prompt", "options", "answer", "why", "reason"}
            and item["answer"] == old.solve(item) and item["prompt"] == test["questions"][0]["prompt"]
            and all(key not in str(review) for key in (A, test["id"], ctx["booking"])), "review must be blind")
    send(site, MENTOR, "resolve", 403, id=item["id"], decision="confirmed")
    send(site, "admin", "resolve", id=item["id"], decision="confirmed")
    send(site, "admin", "resolve", 409, id=item["id"], decision="dismissed")
    checked = send(site, A, "read", details=1, **ctx)["test"]
    require(checked["appeals"][0]["state"] == "confirmed" and checked["result"] == answered["test"]["result"],
            "review changed first answers")
    card = old.post(site, B, contexts[B], "finish")["test"]
    old.post(site, B, contexts[B], "answer", **old.answers(card, 0, 0))
    print("PASS separate check-in, listening, confidence and score; private first answers, appeal and blind review", flush=True)


def hints(site):
    topic = "travel"
    data = dict(topic=topic, id=str(uuid4()), choice=0, consent=1)
    send(site, A, "contribute", 400, **dict(data, consent=0))
    send(site, A, "contribute", 400, text="原题", **data)
    for _ in range(2):
        mine = send(site, A, "contribute", **data)
        require(len(mine["mine"]) == 1 and not mine["library"], "pending hint leak")
    send(site, B, "retract", 403, topic=topic, id=data["id"])
    review = send(site, "admin", "review")["hints"]
    require(len(review) == 1 and set(review[0]) == {"id", "topic", "text"} and A not in str(review)
            and data["id"] not in str(review), "reused contributor identity or id")
    mod = dict(id=review[0]["id"], decision="approved", checked=1)
    send(site, "admin", "moderate", 400, **dict(mod, checked=0))
    send(site, "reviewer", "moderate", 403, **mod)
    send(site, "admin", "moderate", **mod)
    seen = send(site, B, "hints", topic=topic)
    require(not seen["mine"] and seen["library"] == [review[0]["text"]], "published hint")
    send(site, A, "retract", topic=topic, id=data["id"])
    send(site, A, "contribute", 409, **data)
    require(not send(site, B, "hints", topic=topic)["library"], "retracted hint remained visible")
    data["id"] = str(uuid4())
    send(site, A, "contribute", **data)
    mod["id"] = send(site, "admin", "review")["hints"][0]["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        approval = pool.submit(send, site, "admin", "moderate", (200, 409), **mod)
        removal = pool.submit(send, site, A, "retract", topic=topic, id=data["id"])
        approval.result()
        removal.result()
    send(site, "admin", "moderate", 409, **mod)
    require(not send(site, B, "hints", topic=topic)["library"] and not send(site, "admin", "review")["hints"],
            "revocation lost an approval race")
    print("PASS explicit consent, no free text, separate blind ids, moderation, withdrawal and race", flush=True)


def retest(site, slot, contexts):
    with patch.object(mobile197, "UI_PAIR", (A, B)):
        mobile197.synthetic_times(site, slot, contexts, follow_up=True)
    ctx = contexts[A]
    send(site, A, "checkin", 409, **ctx)
    test = send(site, A, "read", details=1, **ctx)["test"]
    require(test["stage"] == "ready" and test["round"] == 2 and "result" not in test
            and not test["changes"], "early comparison or missed 21h")
    form = dict(old.answers(test, *map(old.solve, test["questions"])), round=2)
    done = send(site, A, "answer", details=1, **ctx, **form)
    require(done["test"]["result"]["score"] == 2 and done["receipt"]["solved"] == 1
            and len(done["test"]["changes"]) == 2 and all(done["test"]["changes"]), "scores or differences mixed")
    send(site, A, "answer", 409, **ctx, **dict(form, b=(form["b"]+1) % 3))
    late = send(site, B, "read", details=1, **contexts[B])["test"]
    require(late["stage"] == "missed" and not late["questions"] and not late["changes"], "29h not expired")
    send(site, B, "answer", 409, **contexts[B], **dict(form, id=late["id"]))
    print("PASS 21h and 29h synthetic windows, immutable retest and owner-only comparison", flush=True)


def verify(port, vault, browser):
    site = Campus(port, vault)
    before = peer.tickets(site)
    slot, contexts = old.reserve(site)
    send(site, A, "checkin", 409, **contexts[A])
    old.start_slot(site, slot, contexts)
    lessons(site, contexts)
    hints(site)
    if browser:
        old.post(site, MENTOR, contexts[WEB], "say", id=str(uuid4()), choice=0)
        env = {k: v for k, v in os.environ.items() if k.upper() == "CAMPUS_BROWSER"
               or not k.upper().startswith(("CAMPUS_", "AI_", "DASHSCOPE", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
        env.update(CAMPUS_FIXTURE_PORT=str(port), CAMPUS_UI_ACCOUNTS=str(site.vault),
                   CM_PEER_SLOT=slot["id"], CM_PEER_BOOKING=contexts[WEB]["booking"])
        subprocess.run(["node", "lab/study203.cjs"], cwd=fixture.ROOT, env=env, timeout=180, check=True)
    retest(site, slot, contexts)
    require(peer.tickets(site) == before, "changed unrelated ticket state")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true")
    args = parser.parse_args()
    with patch.object(fixture, "checks", lambda port, vault: verify(port, vault, not args.api_only)):
        fixture.isolated()
