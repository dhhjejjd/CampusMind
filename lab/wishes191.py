"""Exercise wish planning over HTTP on a disposable H2 + Tomcat fixture only.

python -B lab/wishes191.py             # API checks and a fresh browser case
python -B lab/wishes191.py --api-only  # skip the browser
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import re
import subprocess
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import plan_save175 as fixture
from plan_save175 import require
from rounds188 import Campus, FIRST, SECOND, UI_PAIR, OTHER_STAFF


PATH = "/compat/wishes"
PLACE = "文理楼"
BOTH = (UI_PAIR[0], FIRST[0])
ONLY_A = (UI_PAIR[1], FIRST[1])
ONLY_B = SECOND
STUDENTS = BOTH + ONLY_A + ONLY_B
AUTHOR = BOTH[0]
EXPECTED = dict(unique=6, singleA=4, singleB=4, preferred=1,
                acrossA=3, acrossB=3, gain=2, reason="split", flexible=2, yesA=4, yesB=4)


def events(site):
    # Admin sees all drafts, even an orphan not linked back to its wish.
    return {e["id"]: e for e in site.call("admin", "/api/state")["events"]}


def tickets(site):
    return {uid: sorted((t["ticket_id"], t["event_id"], t["state"], t["expires"])
                        for t in site.call(uid, "/api/state")["mine"]) for uid in STUDENTS}


class Wish:
    def __init__(self, site, day, title, gap=7200):
        self.site, self.id, self.title = site, str(uuid4()), title
        self.a = site.now // 60 * 60 + day * 86400
        self.b = self.a + gap
        self.post(AUTHOR, "propose", title=title, kind="工作坊", minimum_count=2, maximum_count=4,
                  slot_a=self.a, slot_b=self.b, cutoff=self.a - 86400)
        require("splitPlan" not in self.read(), "no preview before claim")
        self.post("club", "split", 403, place=PLACE, snapshot="0" * 64)
        self.post("club", "claim")

    def post(self, uid, action, expected=200, **fields):
        form = dict(id=self.id, action=action, **fields)
        return fixture.call(self.site.port, PATH, self.site.tokens[uid], form, (expected,))[1]

    def read(self, uid="club"):
        return next(w for w in self.site.call(uid, PATH) if w["id"] == self.id)

    def vote(self, uid, slot, answer="yes"):
        self.post(uid, "vote", slot_no=slot, answer=answer)

    def populate(self):
        for slot, exclusive in ((1, ONLY_A), (2, ONLY_B)):
            for uid in exclusive + BOTH:
                self.vote(uid, slot)
        self.vote(ONLY_A[0], 2, "maybe")
        self.vote(ONLY_B[0], 1, "no")
        self.vote(BOTH[0], 1)  # Duplicate ballot.
        counts = {(r["slot_no"], r["answer"]): r["total"] for r in self.read()["votes"]}
        require(counts == {(1, "yes"): 4, (2, "yes"): 4, (1, "no"): 1, (2, "maybe"): 1},
                "vote replacement and per-slot counts")

    def preview(self, expected=EXPECTED):
        row = self.read()
        require(row["owner"] == "club" and row["event_id"] is None and row["second_event_id"] is None
                and row["serverNow"] < row["cutoff"], "claimed wish with open voting and no draft")
        plan = row["splitPlan"]
        require(all(plan[k] == v for k, v in expected.items()), "unexpected preview for " + self.title)
        require(set(plan) <= set(EXPECTED) | {"snapshot", "flexible", "yesA", "yesB"}
                and re.fullmatch("[0-9a-f]{64}", plan["snapshot"])
                and not any(uid in str(plan) for uid in STUDENTS), "preview must contain only aggregate figures")
        return dict(place=PLACE, snapshot=plan["snapshot"])


def check_rejections(site):
    before = events(site)
    wish = Wish(site, 21, "双时段报名意愿")
    # Two flexible people cannot fill two quorums. Four can, but one session already fits all.
    for group, reason, count in ((BOTH, "quorum", 2), (ONLY_A, "no_gain", 4)):
        for uid in group:
            wish.vote(uid, 1)
            wish.vote(uid, 2)
        form = wish.preview(dict(unique=count, singleA=count, singleB=count, acrossA=0,
                                 acrossB=0, gain=0, reason=reason))
        wish.post("club", "split", 409, **form)
    overlap = Wish(site, 22, "候选时间相交", gap=3599)
    overlap.populate()
    form = overlap.preview(dict(EXPECTED, acrossA=0, acrossB=0, gain=0, reason="overlap"))
    overlap.post("club", "split", 409, **form)
    for item in (wish, overlap):
        item.post(AUTHOR, "close")
        require("splitPlan" not in item.read(), "closed wish must hide the preview")
    require(events(site) == before, "rejected suggestions created drafts")
    print("PASS distinct quorum, no gain, overlapping hours and closed wishes", flush=True)


def check_draft(event, wish, start, capacity):
    require((event["owner"], event["title"], event["phase"], event["place"], event["capacity"],
             event["starts"], event["ends"]) ==
            ("club", wish.title, "draft", PLACE, capacity, start, start + 3600), "draft fields")
    require(all(event[k] == 0 for k in ("booked", "waiting", "offered", "arrived")), "empty draft")


def check_split(site):
    before = events(site)
    wish = Wish(site, 23, "数据库共学 · 并发提交")
    wish.populate()
    wish.post(AUTHOR, "vote", 400, slot_no=4294967297, answer="no")
    initial = wish.preview()
    for uid in ("club2", "admin", AUTHOR, ONLY_B[0]):
        require("splitPlan" not in wish.read(uid), "private owner preview")
    for uid in (*OTHER_STAFF, AUTHOR, ONLY_B[0]):
        wish.post(uid, "split", 403, **initial)
    wish.post("club", "split", 400, capacity=99, **initial)
    wish.post("club", "split", 409, place=PLACE, snapshot="0" * 64)

    # A flexible voter retracts B. The balanced answer still fits, but the reviewed counts changed.
    wish.vote(BOTH[0], 2, "maybe")
    revised = wish.preview(dict(EXPECTED, singleB=3, yesB=3, flexible=1))
    require(revised != initial, "ballot change must invalidate the old snapshot")
    wish.post("club", "split", 409, **initial)
    wish.vote(BOTH[0], 2)
    form = wish.preview()
    require(events(site) == before, "invalid request left a draft")

    barrier = Barrier(2)

    def submit(_):
        barrier.wait(timeout=10)
        return wish.post("club", "split", **form)

    with ThreadPoolExecutor(max_workers=2) as pool:
        result, retry = pool.map(submit, range(2))
    require(result == retry == wish.post("club", "split", **form), "concurrent and sequential replay")
    require(set(result) == {"id", "event", "secondEvent"} and result["id"] == wish.id, "split response")
    a, b = result["event"], result["secondEvent"]
    wish.post("club", "split", 409, **dict(form, place="讲堂群"))
    wish.post("club", "split", 409, **revised)
    wish.post("club2", "split", 403, **form)
    wish.post(AUTHOR, "vote", 400, slot_no=1, answer="no")
    linked = wish.read()
    require((linked["event_id"], linked["second_event_id"], linked["phase"], linked["second_phase"])
            == (a, b, "draft", "draft") and "splitPlan" not in linked, "two linked unapproved drafts")
    after = events(site)
    require(a != b and after.keys() - before.keys() == {a, b}, "exactly two new events across retries")
    check_draft(after[a], wish, wish.a, 3)
    check_draft(after[b], wish, wish.b, 3)
    require(not {a, b}.intersection(e["id"] for e in site.call(AUTHOR, "/api/state")["events"]),
            "student catalog must not include private drafts")
    for uid, action in (("club", "submit"), ("admin", "approve")):
        site.call(uid, "/api/" + action, {"id": b, "revision": events(site)[b]["revision"]})
    published = wish.read(AUTHOR)
    require(published["phase"] == "draft" and published["second_phase"] == "live", "B approved independently")
    print("PASS owner access, stale ballot, 6 unique voters, 3+3 seats, gain 2, one pair across retries", flush=True)


def check_rollback(site):
    wish = Wish(site, 24, "数据库共学 · 场地复核")
    wish.populate()
    form = wish.preview()
    # Only B collides. A must not survive as an orphan when B fails.
    blocker = dict(title="第二时段占用", starts=wish.b, ends=wish.b + 3600,
                   deadline=wish.b, place=PLACE, capacity=4)
    busy = site.call("club", "/api/create", blocker)["id"]
    for uid, action in (("club", "submit"), ("admin", "approve")):
        site.call(uid, "/api/" + action, {"id": busy, "revision": events(site)[busy]["revision"]})
    before = events(site)
    require(before[busy]["phase"] == "live", "B venue occupied by a published event")
    wish.post("club", "split", 400, **form)
    require(events(site) == before and wish.preview() == form, "failed B must roll back both drafts and links")

    single = dict(title=wish.title, starts=wish.a, ends=wish.a + 3600, deadline=wish.a, place=PLACE, capacity=4)
    for mismatch in (dict(title="不匹配"),dict(ends=wish.a+3601),dict(deadline=wish.a-300)):
        wish.post("club", "draft", 400, **dict(single, **mismatch))
    event = wish.post("club", "draft", **single)["event"]
    wish.post("club", "split", 409, **form)
    row = wish.read()
    require(row["event_id"] == event and row["second_event_id"] is None
            and "splitPlan" not in row, "single draft linkage")
    after = events(site)
    require(after.keys() - before.keys() == {event}, "single draft only")
    check_draft(after[event], wish, wish.a, 4)
    print("PASS second venue collision rolls back both drafts, original single draft still works", flush=True)


def check_browser(site):
    wish = Wish(site, 25, "数据库共学 · 拼场体验")
    wish.populate()
    wish.preview()
    env = {k: v for k, v in os.environ.items() if k.upper() == "CAMPUS_BROWSER"
           or not k.upper().startswith(("CAMPUS_", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
    env.update(CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault), CM_WISH_ID=wish.id)
    subprocess.run(["node", "lab/wishes191.cjs"], cwd=fixture.ROOT, check=True, timeout=180, env=env)


def verify(port, vault, browser):
    site = Campus(port, vault)
    original = tickets(site)
    check_rejections(site)
    check_split(site)
    check_rollback(site)
    require(tickets(site) == original, "voting and draft creation must preserve all six students' tickets")
    print("PASS all six ticket histories unchanged", flush=True)
    if browser:
        check_browser(site)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="skip the browser case")
    options = parser.parse_args()
    with patch.object(fixture, "checks", lambda port, vault: verify(port, vault, not options.api_only)):
        fixture.isolated()
