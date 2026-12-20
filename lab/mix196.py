"""Read-only mixed previews, with synthetic data in two separate loopback H2 fixtures.

python -B lab/mix196.py             # default privacy, explicit demo, browser
python -B lab/mix196.py --api-only  # skip only the browser
"""

import argparse
import os
import re
import secrets
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import peer193 as peer
import plan_save175 as fixture
from plan_save175 import require
from rounds188 import Campus, FIRST, SECOND, UI_PAIR, OTHER_STAFF
from wishes191 import Wish, PLACE, events, tickets


TITLE = "时间边界：首尾相接怎么算"
ONLY_A = (UI_PAIR[1], SECOND[1])
ONLY_B = (UI_PAIR[0], SECOND[0])
BOTH = FIRST
VOTERS = ONLY_A + ONLY_B + BOTH
MENTOR = "trial196_mentor"
FIXTURE = ",".join(("club", MENTOR, peer.MENTOR, *VOTERS))


def mentor(site):
    # A seventh student provides the short session and is never counted among the voters.
    form = dict(user=MENTOR, password=secrets.token_urlsafe(24))
    fixture.call(site.port, "/api/auth/register", form=form)
    site.tokens[MENTOR] = fixture.call(site.port, "/api/auth/login", form=form)[1]["token"]
    peer.qualify(site, site, MENTOR)


def offer(wish):
    form = peer.command("offer", topic="boundary", starts=wish.b, capacity=2)
    peer.post(wish.site, MENTOR, form)
    return form["id"]


def seed(site, day, title=TITLE, gap=7200):
    wish = Wish(site, day, title, gap)
    for slot, students in ((1, ONLY_A + BOTH), (2, ONLY_B + BOTH)):
        for uid in students:
            wish.vote(uid, slot)
    wish.vote(BOTH[0], 1)
    wish.vote(ONLY_A[0], 2, "maybe")
    for uid in VOTERS:
        view = wish.read(uid)
        require(view["mixTopic"] == "boundary" and view["mixEligible"] is (uid not in ONLY_A)
                and not view["mixOnline"] and type(view["mixVersion"]) is int, "eligibility follows B=yes")
    owner = wish.read()
    require(owner["mixTopic"] == "boundary" and not {"mixEligible", "mixOnline", "mixVersion"}.intersection(owner),
            "organizer received an individual's decision")
    return wish


def decide(wish, uid, yes):
    old = wish.read(uid)["mixVersion"]
    ack = wish.post(uid, "online", revision=str(old), answer="yes" if yes else "no")
    row = wish.read(uid)
    require(row["mixOnline"] is yes and row["mixVersion"] > old, "online decision did not advance")
    require(ack == dict(id=wish.id, mixVersion=row["mixVersion"], mixOnline=yes), "decision acknowledgement")
    return old


def preview(wish, **fields):
    response = wish.post("club", "mix", place=PLACE, **fields)
    require(set(response) == {"id", "mix"} and response["id"] == wish.id, "unexpected preview envelope")
    result = response["mix"]
    require(not any(uid in str(result) for uid in (*VOTERS, MENTOR)), "preview named a participant")
    return result


def assert_standard(wish, seats):
    result = preview(wish)
    require(result["demo"] is True and result["unique"] == 6 and result["aOpen"] and result["bOpen"]
            and not result["overlap"] and re.fullmatch(r"[a-f0-9]{64}", result["snapshot"]), "demo metadata")
    require(result["baseline"] == dict(a=3, b=3, peer=0, covered=6)
            and result["withoutB"] == dict(a=4, b=0, peer=0, covered=4)
            and result["withPeer"] == dict(a=4, b=0, peer=seats, covered=4+seats),
            "six different people, four A seats and only authorized short-session seats")
    fair = result["equalBudget"]
    require(fair["limitMinutes"] == 120 and fair["usedMinutes"] == (75 if seats == 2 else 120)
            and fair["plan"]["covered"] == 6 and fair["waiting"] == fair["protectedCount"] == 0,
            "equal-budget plan must retain full coverage")
    require(preview(wish, snapshot=result["snapshot"]) == result, "preview changed without any input change")
    return result["snapshot"]


def stale(wish, snapshot):
    wish.post("club", "mix", 409, place=PLACE, snapshot=snapshot)


def unchanged(site, slot):
    view = peer.read(site, MENTOR)
    require(view["slots"][slot]["available"] == 2 and not view["bookings"], "preview occupied a peer seat")
    require(all(not peer.read(site, uid)["bookings"] for uid in VOTERS), "preview created a reservation")


def check_private(site):
    before = events(site)
    wish = seed(site, 3)
    slot = offer(wish)
    for uid in ONLY_B:
        decide(wish, uid, True)
    goal = dict(sameGoal=1, topic='boundary', slotA=wish.a, starts=wish.b)
    full = preview(wish)
    confirmed = preview(wish, **goal)
    decide(wish, ONLY_B[0], False)
    reduced = preview(wish)
    require(confirmed == preview(wish, **goal) and set(confirmed) == set(full) | {'changeNote'}
            and confirmed['snapshot'] == '' and isinstance(confirmed['changeNote'], str)
            and not re.search(r"\d", confirmed['changeNote']), "private comparison exposed details")
    for view in (full, reduced):
        require(set(view) == {"demo", "snapshot", "summary", "aOpen", "bOpen", "overlap"}
                and view["demo"] is False and view["snapshot"] == "" and view["summary"]
                and not any(type(value) in (int, float, list, dict) for value in view.values())
                and not re.search(r"\d", view["summary"]), "default response exposed counts or a fingerprint")
    require(full == reduced, "default preview disclosed one learner's refusal")
    unchanged(site, slot)
    require(events(site) == before, "default preview changed an event")
    print("PASS default mode hides headcounts, plans, snapshot and individual consent changes", flush=True)


def check_consent(site, wish):
    for uid in ("club2", "admin", *VOTERS):
        wish.post(uid, "mix", 403, place=PLACE)
    for uid in ("club", *OTHER_STAFF):
        wish.post(uid, "online", 403, answer="yes", revision="0")
    ineligible = ONLY_A[0]
    wish.post(ineligible, "online", 400, answer="yes", revision=wish.read(ineligible)["mixVersion"])
    student, other = ONLY_B
    original_ballots = {uid: wish.read(uid)["mine"] for uid in VOTERS}
    revision = wish.read(student)["mixVersion"]
    wish.post(student, "online", 400, answer="yes", revision=revision, student=other)
    wish.post(student, "online", 400, answer="maybe", revision=revision)
    require(not wish.read(student)["mixOnline"] and not wish.read(other)["mixOnline"], "invalid consent accepted")

    none = assert_standard(wish, 0)
    slot = offer(wish)
    assert_standard(wish, 0)
    decide(wish, student, True)
    decide(wish, other, True)
    stale(wish, none)
    full = assert_standard(wish, 2)
    old = decide(wish, student, False)
    wish.post(student, "online", 409, answer="yes", revision=old)
    require(not wish.read(student)["mixOnline"] and wish.read(other)["mixOnline"], "stale tab reversed refusal")
    stale(wish, full)
    assert_standard(wish, 1)
    require(all(wish.read(uid)["mine"] == original_ballots[uid] for uid in VOTERS),
            "online refusal must not rewrite either in-person vote")

    decide(wish, student, True)
    full = assert_standard(wish, 2)
    before_vote = wish.read(student)["mixVersion"]
    wish.vote(student, 2, "no")
    changed = wish.read(student)
    require(not changed["mixEligible"] and not changed["mixOnline"], "negative ballot retained consent")
    stale(wish, full)
    reduced = preview(wish)
    require(reduced["unique"] == 5 and reduced["withPeer"]["covered"] == 5,
            "no-vote counted in the rehearsal")
    wish.vote(student, 2)
    wish.post(student, "online", 409, answer="yes", revision=before_vote)
    require(not wish.read(student)["mixOnline"], "new ballot resurrected old consent")
    assert_standard(wish, 1)
    decide(wish, student, True)
    full = assert_standard(wish, 2)
    unchanged(site, slot)
    peer.post(site, MENTOR, peer.command("close", slot))
    stale(wish, full)
    assert_standard(wish, 0)
    print("PASS 6 to 4 to 6 to 5, refusal wins over stale tab, ballot reset, volunteer closure", flush=True)


def check_venues(site, wish):
    original = events(site)
    slot = offer(wish)
    snapshot = assert_standard(wish, 2)
    blocker = dict(title="模拟场馆临时占用", starts=wish.b, ends=wish.b + 3600,
                   deadline=wish.b, place=PLACE, capacity=4)
    event = site.call("club", "/api/create", blocker)["id"]
    for uid, action in (("club", "submit"), ("admin", "approve")):
        site.call(uid, "/api/" + action, dict(id=event, revision=events(site)[event]["revision"]))
    stale(wish, snapshot)
    changed = preview(wish)
    require(changed["equalBudget"]["limitMinutes"] == 60 and changed["equalBudget"]["plan"]["covered"] == 4,
            "lost B cannot buy another 15 minutes")
    require(changed["aOpen"] and not changed["bOpen"] and changed["baseline"]["covered"] == 4
            and changed["withPeer"]["covered"] == 6, "B room occupancy not reflected")
    unchanged(site, slot)
    require(events(site).keys() - original.keys() == {event}, "simulation created extra events")
    peer.post(site, MENTOR, peer.command("close", slot))
    print("PASS actual B venue conflict invalidates old preview, no bookings or drafts", flush=True)


def browser_case(site):
    wish = seed(site, 6)
    slot = offer(wish)
    for uid in ONLY_B:
        decide(wish, uid, True)
    assert_standard(wish, 2)
    env = {k: v for k, v in os.environ.items() if k.upper() == "CAMPUS_BROWSER"
           or not k.upper().startswith(("CAMPUS_", "AI_", "DASHSCOPE", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
    env.update(CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault), CM_WISH_ID=wish.id)
    subprocess.run(["node", "lab/mix196.cjs"], cwd=fixture.ROOT, check=True, timeout=180, env=env)
    unchanged(site, slot)


def check_demo(site, browser):
    before = events(site)
    for title in ("摄影交流", "时间边界整场上机实验课"):
        unrelated = Wish(site, 2, title)
        require("mixTopic" not in unrelated.read(), "unsuitable title should not be eligible")
        unrelated.post("club", "mix", 400, place=PLACE)
        unrelated.post(UI_PAIR[0], "close")
    overlap = seed(site, 3, "半开区间答疑", gap=3599)
    rehearsal = preview(overlap)
    require(rehearsal["overlap"] and rehearsal["baseline"]["covered"] == 4, "overlapping hours double-counted")
    overlap.post(UI_PAIR[0], "close")
    wish = seed(site, 4, "时间区间端点练习")
    check_consent(site, wish)
    require(events(site) == before, "rehearsal changed activities")
    check_venues(site, wish)
    wish.post(UI_PAIR[0], "close")
    require("mixTopic" not in wish.read(), "closed wish retained the rehearsal")
    before = events(site)
    if browser:
        browser_case(site)
    require(events(site) == before, "browser rehearsal changed activities")


def verify(port, vault, demo, browser):
    site = Campus(port, vault)
    original = tickets(site)
    mentor(site)
    if demo:
        check_demo(site, browser)
    else:
        check_private(site)
    require(tickets(site) == original, "a preview modified original tickets")
    print("PASS all six ticket histories unchanged", flush=True)


def isolated(demo, browser):
    # The shared fixture strips CAMPUS_* from the host. Add only this explicit flag
    # to its temporary service process; leave client and host environments untouched.
    def launch(cmd, **kwargs):
        require("local_run.py" in cmd and "--data" in cmd, "only a disposable server may run in demo mode")
        if demo:
            kwargs["env"].update(CAMPUS_MIX_DEMO="1", CAMPUS_MIX_FIXTURE=FIXTURE)
        else:
            require("CAMPUS_MIX_DEMO" not in kwargs["env"], "expected private defaults")
        return subprocess.Popen(cmd, **kwargs)

    server = SimpleNamespace(Popen=launch, DEVNULL=subprocess.DEVNULL, STDOUT=subprocess.STDOUT)
    with patch.object(fixture, "subprocess", server), patch.object(
            fixture, "checks", lambda port, vault: verify(port, vault, demo, browser)):
        fixture.isolated()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="skip only the browser")
    args = parser.parse_args()
    isolated(False, False)
    isolated(True, not args.api_only)
