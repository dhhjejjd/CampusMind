"""Exercise lesson cards and private first answers on a disposable H2 + Tomcat only.

python -B lab/study194.py             # API checks, then browser as a fresh learner
python -B lab/study194.py --api-only  # skip the browser

Only the generated slot's start is shifted in the synthetic H2. No clock changes.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
from threading import Barrier
from unittest.mock import patch
from urllib import error, parse, request
from uuid import UUID, uuid4

import psutil

import help192
import peer193 as peer
import plan_save175 as fixture
from plan_save175 import require
from rounds188 import Campus, OTHER_STAFF, SECOND, UI_PAIR


PATH = "/compat/study-lab"
MENTOR = peer.TUTOR
A, B = SECOND
WEB, OUTSIDER = UI_PAIR


def post(site, uid, context, action="read", expected=(200,), **fields):
    form = dict(context, action=action, **fields)
    headers = {"Authorization": "Bearer " + site.tokens[uid]} if uid else {}
    req = request.Request(f"http://127.0.0.1:{site.port}{PATH}",
                          parse.urlencode(form, doseq=True).encode("ascii"), headers)
    http = request.build_opener(request.ProxyHandler({}), fixture.NoRedirect())
    try:
        response = http.open(req, timeout=12)
    except error.HTTPError as exc:
        response = exc
    with response:
        require(response.status in expected, f"{action} returned {response.status}, expected {expected}")
        require("no-store" in response.headers.get("Cache-Control", ""), "private lesson must not be cached")
        body = json.load(response)
        if response.status != 200:
            require(set(body) == {"error"} and body["error"], "error must not disclose lesson data")
            return None
        require(set(body) <= {"now", "topic", "mentor", "window", "starts", "prompts", "options",
                              "lines", "test"}, "unexpected learner data")
        for line in body["lines"]:
            require(set(line) == {"side", "text", "at"} and line["side"] in ("student", "mentor"),
                    "unexpected whiteboard data")
        if body["mentor"]:
            require("test" not in body, "mentor can see test data")
        else:
            require(body["prompts"] == [], "student can see mentor prompts")
        return body


def reserve(site):
    peer.qualify(site, site, MENTOR)
    slot = peer.offer(site, next(peer.free_dates(site)), capacity=3)
    peer.post(site, MENTOR, slot)
    contexts = {}
    for uid in (A, B, WEB):
        help192.call(site, uid, help192.proposal())
        hold = peer.command("hold", slot=slot["id"])
        peer.post(site, uid, hold)
        ctx = contexts[uid] = dict(booking=hold["id"])
        peer.post(site, uid, peer.command("accept", hold["id"]))
        view = post(site, uid, ctx)
        require(view["window"] == "before" and view["starts"] == slot["starts"]
                and not view["mentor"] and "test" not in view, "upcoming booking revealed test")
        post(site, uid, ctx, "finish", (409,))
    post(site, MENTOR, contexts[A], "say", (409,), id=str(uuid4()), choice=0)
    return slot, contexts


def start_slot(site, slot, contexts):
    # Accept no database URL. Match only the H2 child of this test run and its unique base directory.
    root = site.vault.parent.resolve()
    require(root.name.startswith("cm175-") and (root / "campus.mv.db").is_file()
            and site.port not in fixture.BLOCKED, "synthetic H2 directory required")
    ports = set()
    for child in psutil.Process().children(recursive=True):
        args = child.cmdline()
        if ("org.h2.tools.Server" in args and "-baseDir" in args
                and Path(args[args.index("-baseDir") + 1]).resolve() == root):
            ports.add(int(args[args.index("-tcpPort") + 1]))
    require(len(ports) == 1 and ports.isdisjoint(fixture.BLOCKED) and 1024 < min(ports) < 65536,
            "exactly one private loopback H2 port required")
    jdbc = f"jdbc:h2:tcp://127.0.0.1:{ports.pop()}/./campus;MODE=MySQL;DATABASE_TO_LOWER=TRUE;IFEXISTS=TRUE"
    jar = os.getenv("CM_H2", Path.home() / ".m2/repository/com/h2database/h2/2.2.224/h2-2.2.224.jar")
    key = UUID(slot["id"])
    ids = ",".join(f"'{UUID(c['booking'])}'" for c in contexts.values())
    start = int(peer.read(site, MENTOR)["now"]) - 60
    sql = (f"UPDATE peer_slot SET starts={start} WHERE id='{key}' AND starts={int(slot['starts'])} AND closed=0 "
           f"AND (SELECT COUNT(*) FROM peer_booking WHERE slot='{key}' AND state='accepted' AND id IN ({ids}))=3")
    subprocess.run(["java", "-cp", str(jar), "org.h2.tools.Shell", "-url", jdbc, "-user", "sa",
                    "-password", "", "-sql", sql], check=True, timeout=25, stdout=subprocess.DEVNULL)
    for uid, ctx in contexts.items():
        row = peer.booking(site, uid, ctx["booking"], "accepted", MENTOR)
        require(row["starts"] == start, "synthetic start update failed")
    print("PASS one synthetic slot moved to server time minus 60s, all three appointments accepted", flush=True)


def check_board(site, ctx, other):
    for uid in (None, OUTSIDER, B, "club", *OTHER_STAFF):
        post(site, uid, ctx, expected=(403,))
    post(site, A, ctx, topic="boundary", expected=(400,))
    post(site, A, {}, expected=(400,))
    teacher = post(site, MENTOR, ctx)
    learner = post(site, A, ctx)
    require(teacher["mentor"] and teacher["window"] == learner["window"] == "open"
            and len(teacher["prompts"]) == 3 and all(teacher["prompts"])
            and not learner["mentor"] and "test" not in learner, "open card visibility")
    post(site, MENTOR, ctx, "finish", (403,))
    post(site, A, ctx, "say", (400,), id=str(uuid4()), choice=0, text="未经确认的内容")
    for uid, view in [(MENTOR, teacher), (A, learner)]:
        post(site, uid, ctx, "say", (400,), id=str(uuid4()), choice=len(view["options"]))
        msg = dict(id=str(uuid4()), choice=0)
        post(site, uid, ctx, "say", **msg)
        post(site, uid, ctx, "say", **msg)
        post(site, uid, ctx, "say", (409,), **dict(msg, choice=1))
    student = post(site, A, ctx)
    lines = student["lines"]
    require(lines == post(site, MENTOR, ctx)["lines"] and
            [(x["side"], x["text"]) for x in lines] ==
            [("mentor", teacher["options"][0]), ("student", learner["options"][0])],
            "approved phrases must appear exactly once on both sides")
    require(not post(site, B, other)["lines"] and "test" not in student,
            "group peer saw another learner's notes or a test opened automatically")
    print("PASS mentor-only prompts, private phrase exchange, replay and unrelated role denial", flush=True)


def ready(view):
    test = view["test"]
    require(test["round"] == 1 and test["stage"] == "ready" and len(test["questions"]) == 2,
            "expected a new two-question first attempt")
    require(set(test) <= {"id", "stage", "round", "opens", "closes", "questions"}
            and all(set(q) == {"prompt", "options"} and q["prompt"] and len(q["options"]) >= 2
                    for q in test["questions"]), "solution or seed exposed before first attempt")
    return test


def solve(question):
    """Recompute from only the presented times, walk duration and shuffled labels."""
    prompt = question["prompt"]
    start, end, following, finish = [60 * int(h) + int(m) for h, m in re.findall(r"(\d\d):(\d\d)", prompt)]
    walk = int(re.search(r"转场需 (\d+) 分钟", prompt).group(1))
    clash = start < finish and following < end
    label = ("有重叠，不能全程参加" if clash else
             "无重叠，能全程参加" if end + walk <= following else "无重叠，不能全程参加")
    return question["options"].index(label)


def answers(test, a, b):
    return dict(id=test["id"], round=1, a=a, b=b)


def check_waiting(view, first, chosen, earliest):
    test = view["test"]
    require(set(test) <= {"id", "stage", "round", "opens", "closes", "questions", "firstScore", "result"}
            and test["id"] == first["id"] and test["round"] == 1 and test["stage"] == "waiting"
            and test["questions"] == first["questions"],
            "first answer must not unlock next-day questions")
    require(test["closes"] - test["opens"] == 8 * 3600
            and earliest <= test["opens"] - 20 * 3600 <= view["now"], "20–28 hour follow-up window")
    result = test["result"]
    require(result["answers"] == [chosen["a"], chosen["b"]] and len(result["why"]) == 2
            and all(result["why"]) and len(result["correct"]) == 2, "missing first answer or explanation")
    require(test["firstScore"] == result["score"] ==
            sum(a == b for a, b in zip(result["answers"], result["correct"])),
            "score must match first answers")
    return test


def check_lesson(site, contexts):
    cards = {}
    for student in (A, B):
        ctx = contexts[student]
        view = post(site, student, ctx, "finish")
        first = ready(view)
        require(not view["lines"] and not view["options"], "active test must not return prompts")
        post(site, student, ctx, "say", (409,), id=str(uuid4()), choice=0)
        cards[student] = first
        require(first == ready(post(site, student, ctx)), "read must not regenerate the attempt")
        key = list(map(solve, first["questions"]))
        chosen = answers(first, *key)
        if student == A:
            chosen["a"] = (chosen["a"] + 1) % len(first["questions"][0]["options"])
        post(site, MENTOR, ctx, "answer", (403,), **chosen)
        post(site, OUTSIDER, ctx, "answer", (403,), **chosen)
        post(site, student, ctx, "answer", (403,), **dict(chosen, id=str(uuid4())))
        post(site, student, ctx, "answer", (400,), **dict(chosen, a=100))
        post(site, student, ctx, "answer", (409,), **dict(chosen, round=2))
        require(first == ready(post(site, student, ctx)), "rejected answers consumed attempt")
        submitted = post(site, student, ctx, "answer", **chosen)
        waiting = check_waiting(submitted, first, chosen, view["now"])
        require(waiting["result"]["correct"] == key
                and waiting["result"]["score"] == (1 if student == A else 2), "independent schedule score")
        other = dict(chosen, b=(chosen["b"] + 1) % len(first["questions"][1]["options"]))
        post(site, student, ctx, "answer", (409,), **other)
        post(site, student, ctx, "answer", (409,), **dict(chosen, round=2))
        require(post(site, student, ctx, "answer", **chosen)["test"] == waiting
                and post(site, student, ctx)["test"] == waiting, "retry overwrote the first score or window")
        post(site, MENTOR, ctx)
    require(cards[A]["id"] != cards[B]["id"], "shared identifiers for different students")
    post(site, A, contexts[A], "answer", (403,), **answers(cards[B], 0, 0))
    require("test" not in post(site, WEB, contexts[WEB]), "another student launched the browser test")
    print("PASS learner-initiated test, recomputed 1/2 and 2/2, immutable first answers, next day locked", flush=True)


def check_solo(site):
    for topic in ("containment", "travel", "literature"):
        ctx = {"topic": topic}
        view = post(site, A, ctx)
        test = ready(view)
        require(view["topic"] == topic and view["window"] == "solo" and not view["mentor"]
                and not view["lines"], "standalone study scope")
    # Race two different first answers to the same literature test.
    gate = Barrier(2, timeout=10)
    forms = [answers(test, choice, 0) for choice in (0, 1)]

    def submit(form):
        gate.wait()
        return post(site, A, ctx, "answer", (200, 409), **form)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, forms))
    require(results.count(None) == 1, "only one concurrent first answer can win")
    index = 1 - results.index(None)
    waiting = check_waiting(results[index], test, forms[index], view["now"])
    require(post(site, A, ctx)["test"] == waiting, "concurrent winner not stored")
    require(ready(post(site, B, ctx))["id"] != test["id"], "cross-account solo test")
    print("PASS independent practice, competing first answers 200/409 and account separation", flush=True)


def check_browser(site, slot, ctx):
    env = {k: v for k, v in os.environ.items() if k.upper() == "CAMPUS_BROWSER"
           or not k.upper().startswith(("CAMPUS_", "AI_", "DASHSCOPE", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
    env.update(CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault),
               CM_PEER_SLOT=slot["id"], CM_PEER_BOOKING=ctx["booking"])
    subprocess.run(["node", "lab/study194.cjs"], cwd=fixture.ROOT, env=env, timeout=180, check=True)


def verify(port, vault, browser):
    site = Campus(port, vault)
    before = peer.tickets(site)
    slot, ctx = reserve(site)
    start_slot(site, slot, ctx)
    check_board(site, ctx[A], ctx[B])
    check_lesson(site, ctx)
    check_solo(site)
    if browser:
        check_browser(site, slot, ctx[WEB])
    require(peer.tickets(site) == before, "study affected the original tickets")
    print("PASS existing campus tickets unchanged", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="skip the browser")
    args = parser.parse_args()
    with patch.object(fixture, "checks", lambda port, vault: verify(port, vault, not args.api_only)):
        fixture.isolated()
