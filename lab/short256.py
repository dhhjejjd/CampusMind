"""Independent short intent, separate help and seat confirmation. Isolated twin Tomcats + H2 only."""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from copy import copy
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import help192
import mix196 as mix
import peer193 as peer
from plan_save175 import require, ROOT
from rounds188 import Campus, SECOND, UI_PAIR
from wishes191 import Wish, tickets


def concurrent(first, second):
    barrier = Barrier(2, timeout=10)

    def execute(fn):
        barrier.wait()
        return fn()

    with ThreadPoolExecutor(max_workers=2) as workers:
        return list(workers.map(execute, [first, second]))


def intent(wish, uid, yes=True):
    return dict(starts=wish.b, topic="boundary", revision=wish.read(uid)["mixVersion"],
                answer="yes" if yes else "no", consent=int(yes))


def apply(wish, uid, yes=True):
    data = intent(wish, uid, yes)
    result = wish.post(uid, "short", **data)
    require(result == dict(id=wish.id, shortOnline=yes, mixVersion=data["revision"]+1),
            "unexpected independent receipt")
    require(wish.read(uid)["shortOnline"] is yes, "intent not reflected")
    return data


def check(wish, uid, status=None, expected=200, **override):
    params=dict(starts=wish.b, topic="boundary", revision=wish.read(uid)["mixVersion"])
    response = wish.post(uid, "shortPreview", expected, **dict(params, **override))
    if expected == 200:
        require(response == {"id":wish.id, "status":status}, "unexpected personal preview")


def guided(wish, uid, action, **fields):
    return dict(id=wish.id, action=action, starts=wish.b, topic="boundary",
                revision=wish.read(uid)["mixVersion"], operation=str(uuid4()), **fields)


def submit(node, uid, data, expected=(200,)):
    status, body = mix.fixture.call(node.port, "/compat/wishes", node.tokens[uid], data, expected)
    if status == 200:
        require(body == dict(id=data["id"], operation=data["operation"]), "unexpected guided response")
    return status


def case(site, other):
    left, right = SECOND
    proposal = Wish(site, 3, mix.TITLE)
    remote = copy(proposal)
    remote.site = other
    proposal.vote(left, 2, "no")
    original = proposal.read(left)["mine"]
    offer = peer.command("offer", topic="boundary", starts=proposal.b, capacity=1)
    peer.post(site, mix.MENTOR, offer)
    slot = offer["id"]
    fields = intent(proposal, left)
    for uid in ("admin", "club"):
        proposal.post(uid, "short", 403, **fields)
    for invalid, status in [({"topic":"travel"},409), ({"starts":proposal.b+1},409),
                            ({"consent":0},400), ({"text":"unused"},400), ({"student":right},400)]:
        remote.post(left, "short", status, **dict(fields, **invalid))
    other_wish = Wish(site, 4, "时间边界整场上机实验课")
    other_wish.post(left, "short", 400, **dict(fields, starts=other_wish.b))
    require(not proposal.read(left)["shortOnline"], "invalid request persisted")
    check(remote, left, expected=403)
    apply(proposal, left)
    check(remote, left, "open")
    check(remote, left, expected=409, starts=proposal.b+1)
    check(remote, left, expected=409, revision=0)
    check(remote, left, expected=400, text="unused")
    require(remote.read(left)["mine"] == original and not remote.read(right)["shortOnline"] and
            "shortOnline" not in remote.read(), "ballot or privacy violation")
    full = mix.preview(remote)
    require(full["unique"] == 1 and full["baseline"]["covered"] == 0
            and full["withPeer"]["peer"] == 1, "only short attendance must be possible")
    proposal.vote(mix.MENTOR, 1)
    check(remote, left, "open")
    require(mix.preview(remote)["withPeer"]["peer"] == 0, "organizer double-counted a helper")
    proposal.vote(mix.MENTOR, 1, "no")
    check(remote, left, "open")
    old = guided(proposal, left, "shortRequest", consent=1)
    submit(other, left, dict(old, consent=0), (400,))
    submit(other, left, dict(old, channel="group"), (400,))
    apply(remote, left, False)
    submit(site, left, old, (409,))
    submit(site, left, guided(proposal, left, "shortRequest", consent=1), (403,))
    proposal.post(left, "short", 409, **fields)
    check(remote, left, expected=403)
    mix.stale(proposal, full["snapshot"])
    require(mix.preview(proposal)["unique"] == 0, "withdrawal still counted")
    apply(remote, left)
    submit(other, left, old, (409,))
    apply(proposal, right)
    for answer in ("yes", "no", "maybe"):
        proposal.vote(left, 2, answer)
        require(remote.read(left)["shortOnline"] and mix.preview(remote)["unique"] == 2,
                "whole-hour ballot changed an independent decision or double-counted")
    proposal.post(left, "online", 409, answer="no", revision=remote.read(left)["mixVersion"])
    for uid in SECOND:
        check(remote, uid, "open")
    before = mix.preview(remote)
    require(before["withPeer"]["peer"] == 1 and peer.read(other, mix.MENTOR)["slots"][slot]["available"] == 1,
            "preview reserved or overcounted")
    require(all(not help192.call(site, uid)["items"] and not peer.read(site, uid)["bookings"] for uid in SECOND),
            "intent created help or reservation")
    print("PASS independent short, no/maybe/no-ballot, legacy isolation, revocation, privacy and stale input", flush=True)
    alternate = help192.call(site, left, help192.proposal(channel="group"))
    require(not peer.read(other, left)["slots"], "group request showed private matching slots")
    peer.post(other, left, peer.command("hold", slot=slot, rid=alternate["id"]), (403,))
    submit(other, left, guided(proposal, left, "shortRequest", consent=1), (409,))
    help192.call(site, left, peer.command("withdraw", alternate["id"]))
    attempts = {}
    for uid in SECOND:
        request = guided(proposal, uid, "shortRequest", consent=1)
        submit(site, uid, request)
        active = help192.active(other, uid)["boundary"]
        submit(other, uid, request)
        require(active == help192.active(site, uid)["boundary"] and active["id"] == request["operation"],
                "repeated request replaced or extended the original")
        attempts[uid] = guided(remote, uid, "shortHold", slot=slot, rid=active["id"])
    check(remote, left, "open")
    apply(proposal, left, False)
    submit(other, left, attempts[left], (409,))
    require(not peer.read(site, left)["bookings"] and help192.active(site, left)["boundary"]["id"] == attempts[left]["rid"],
            "withdrawal should block a pending hold and preserve preexisting help")
    apply(proposal, left)
    submit(site, left, attempts[left], (409,))
    attempts[left] = guided(remote, left, "shortHold", slot=slot, rid=attempts[left]["rid"])
    check(remote, left, "open")
    before = mix.preview(proposal)
    print("PASS revoked between preview and request or hold, wrong channel, consent and request replay", flush=True)
    codes = concurrent(lambda: submit(site, left, attempts[left], (200,409)),
                       lambda: submit(other, right, attempts[right], (200,409)))
    require(sorted(codes)==[200,409], "last seat conflict")
    winner, loser = SECOND[codes.index(200)], SECOND[codes.index(409)]
    key = attempts[winner]["operation"]
    mix.stale(remote, before["snapshot"])
    held = mix.preview(proposal)
    require(held["withPeer"]["peer"]==0 and held["equalBudget"]["protectedCount"]==1,
            "hold or capacity not reflected")
    check(remote, winner, "committed")
    check(remote, loser, "waiting")
    prior = peer.booking(site, winner, key, "held", mix.MENTOR)
    submit(other if winner == left else site, winner, attempts[winner])
    submit(other, winner, dict(attempts[winner], rid=str(uuid4())), (409,))
    submit(other, winner, dict(attempts[winner], slot=str(uuid4())), (409,))
    submit(other, winner, dict(attempts[winner], operation=str(uuid4())), (409,))
    require(peer.booking(other, winner, key, "held", mix.MENTOR) == prior, "retry changed the hold or expiry")
    peer.post(site, loser, peer.command("accept", key), (403,))
    accept = peer.command("accept", key)
    require(concurrent(lambda: peer.post(site, winner, accept),
                       lambda: peer.post(other, winner, accept)) == [200,200], "accept replay failed")
    submit(other, winner, attempts[winner])
    print("PASS lost-reply replay before and after acceptance, changed operation, request or slot rejected", flush=True)
    for node in (site,other):
        view = peer.read(node, mix.MENTOR)
        require(set(view["bookings"]) == {key} and view["bookings"][key]["state"]=="accepted" and
                view["slots"][slot]["available"]==0, "concurrent accepts duplicated the last seat")
    apply(remote, winner, False)
    peer.booking(site, winner, key, "accepted", mix.MENTOR)
    require(mix.preview(proposal)["withPeer"]["peer"]==0, "intent withdrawal cancelled a booking")
    peer.post(other, winner, peer.command("cancel", key))
    require(mix.preview(proposal)["withPeer"]["peer"]==1, "cancel did not restore supply")
    check(remote, loser, "open")
    peer.post(site, mix.MENTOR, peer.command("close", slot))
    submit(other, loser, attempts[loser], (409,))
    check(remote, loser, "waiting")
    require(mix.preview(remote)["withPeer"]["peer"]==0, "closed slot still counted")
    print("PASS shortPreview grant, revision, open to held to open to closed and no seat details", flush=True)
    print("PASS twin Tomcats shared H2, one hold from two requests, two confirmations and one booking, release and closure", flush=True)


def verify(data, first, second, env, cp, browser):
    site = Campus(first, data / "private-accounts.json")
    other = copy(site)
    other.port = second
    original = tickets(site)
    mix.mentor(site)
    case(site, other)
    if browser:
        wish = Wish(site, 5, mix.TITLE)
        mix.offer(wish)
        peer.qualify(site, other, peer.MENTOR)
        peer.post(other, peer.MENTOR, peer.command("offer", topic="boundary", starts=wish.b, capacity=1))
        peer.post(site, mix.MENTOR, peer.command("offer", topic="boundary", starts=wish.b+900, capacity=1))
        wish.vote(UI_PAIR[0], 2, "no")
        client = {k:v for k,v in env.items() if not k.upper().startswith(("CAMPUS_", "CM_"))}
        if os.environ.get("CAMPUS_BROWSER"):
            client["CAMPUS_BROWSER"] = os.environ["CAMPUS_BROWSER"]
        client.update(CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault), CM_WISH_ID=wish.id,
                      CM_SHORT_START=str(wish.b))
        subprocess.run(["node","lab/short256.cjs"], cwd=ROOT, check=True, timeout=120, env=client)
        require(not wish.read(UI_PAIR[0])["shortOnline"], "browser did not revoke")
        require(len(help192.active(other, UI_PAIR[0])) == 1 and
                len(peer.read(other, UI_PAIR[0])["bookings"]) == 1, "withdrawal changed the separate services")
    require(original==tickets(other), "activity tickets changed")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only",action="store_true")
    sys.path.insert(0, str(ROOT/"android/tools"))
    import lab176 as nodes
    with patch.object(peer,"verify",verify), patch.dict(nodes.env,CAMPUS_MIX_DEMO="1",CAMPUS_MIX_FIXTURE=mix.FIXTURE):
        peer.run(False,not parser.parse_args().api_only)
