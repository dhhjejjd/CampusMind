"""Exercise the Android offer transport on JVM against a fresh H2 + loopback Tomcat.

python -B lab/mobile200.py           # JVM protocol checks and independent HTTP readback
python -B lab/mobile200.py --offline # compile only, no HTTP service
"""

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

import help192
import peer193 as peer
import plan_save175 as fixture
from plan_save175 import ROOT, require
from rounds188 import Campus, UI_PAIR


LEARNER, OTHER = UI_PAIR
MENTOR = peer.TUTOR


def compile_probe(output):
    # Same transport and checked org.json dependency as mobile197. No Android device is claimed.
    tools = Path(os.getenv("CAMPUS_ANDROID_TOOLS", ".runtime/android-tools"))
    jar = tools / "json.jar"
    require(hashlib.sha256(jar.read_bytes()).hexdigest() ==
            "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed",
            "verified org.json 20240303 required")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(
        ("CAMPUS_", "AI_", "DASHSCOPE", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
    subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-proc:none", "-cp", str(jar),
                    "-d", output, "android/src/Api.java", "android/src/PeerApi.java",
                    "android/tests/PeerOfferProbe.java"], cwd=ROOT, env=env, check=True, timeout=60)
    cp = os.pathsep.join([output, str(jar)])

    def run(site, student, slot, action, *extra):
        subprocess.run(["java", "-cp", cp, "app.campusmind.mobile.PeerOfferProbe",
                        str(site.vault.parent), str(site.port), student, MENTOR, slot, action, *extra],
                       cwd=ROOT, env=env, check=True, timeout=90)

    return run


def available(site, slot):
    return peer.read(site, MENTOR)["slots"][slot]["available"]


def check_choice(site, run, slot, action):
    before = peer.read(site, LEARNER)
    require(before["slots"][slot]["available"] == 1 and not before["slots"][slot]["mine"],
            "the selected offer must have one free seat")
    run(site, LEARNER, slot, action)
    current = peer.read(site, LEARNER)
    added = current["bookings"].keys() - before["bookings"].keys()
    require(len(added) == 1, "one Android decision must produce one booking despite retries")
    key = next(iter(added))
    accepted = action == "accept"
    row = peer.booking(site, LEARNER, key, "accepted" if accepted else "declined", MENTOR)
    require(row["slot"] == slot and row["starts"] == before["slots"][slot]["starts"]
            and available(site, slot) == (0 if accepted else 1), "wrong slot or incorrect remaining capacity")
    # A late answer must not reverse the student's choice. A declined hold cannot be resurrected.
    peer.post(site, LEARNER, peer.command(action, key))
    peer.post(site, LEARNER, peer.command("decline" if accepted else "accept", key), (409,))
    peer.post(site, LEARNER, peer.command("hold", key, slot=slot), (200,) if accepted else (409,))
    peer.post(site, OTHER, peer.command(action, key), (403,))
    require(peer.read(site, LEARNER)["bookings"] == current["bookings"]
            and not peer.read(site, OTHER)["bookings"], "stale answer or account switch altered a reservation")
    return key


def verify(port, vault, run):
    site = Campus(port, vault)
    original = peer.tickets(site)
    skill = peer.qualify(site, site, MENTOR)
    dates = peer.free_dates(site)

    def offer():
        form = peer.offer(site, next(dates))
        peer.post(site, MENTOR, form)
        return form["id"]

    request = help192.call(site, LEARNER, help192.proposal())
    first, second = offer(), offer()
    require(set(peer.read(site, LEARNER)["slots"]) == {first, second}
            and not peer.read(site, OTHER)["slots"], "only a matching request can see either offer")
    declined = check_choice(site, run, first, "decline")
    require(available(site, second) == 1, "refusing the first time touched the alternate time")
    accepted = check_choice(site, run, second, "accept")
    require(available(site, first) == 1, "accepting the alternate time consumed the declined seat")
    peer.post(site, LEARNER, peer.command("hold", slot=first), (409,))
    require(help192.active(site, LEARNER)[peer.TOPIC] == request, "choice replaced the learner's request")
    print("PASS Android slot selection and HTTP readback: one decline, one acceptance, no duplicate seat",
          flush=True)

    third = offer()
    old = help192.call(site, OTHER, help192.proposal())
    run(site, OTHER, third, "withdraw")
    require(not help192.active(site, OTHER) and not peer.read(site, OTHER)["slots"]
            and not peer.read(site, OTHER)["bookings"] and available(site, third) == 1,
            "withdrawn request left a visible or reserved offer")
    peer.post(site, OTHER, peer.command("hold", slot=third), (403,))
    peer.booking(site, LEARNER, accepted, "accepted", MENTOR)

    fresh = help192.call(site, OTHER, help192.proposal())
    require(old["id"] != fresh["id"], "new consent must not reuse a withdrawn request")
    # Simulate a withdrawal and renewal between the mobile preflight read and POST.
    require(peer.read(site, OTHER)["slots"][third]["available"] == 1,
            "renewed request must have a real offer before testing stale consent")
    stale = peer.command("hold", slot=third, rid=old["id"])
    peer.post(site, OTHER, stale, (409,))
    peer.post(site, OTHER, dict(stale, rid=request["id"]), (409,))
    require(not peer.read(site, OTHER)["bookings"] and available(site, third) == 1
            and help192.active(site, OTHER)[peer.TOPIC] == fresh,
            "previous or foreign request reserved a seat under new consent")
    # A successful hold may be replayed only against the same request.
    replay = peer.command("hold", accepted, slot=second, rid=request["id"])
    peer.post(site, LEARNER, replay)
    peer.post(site, LEARNER, dict(replay, rid=fresh["id"]), (409,))
    peer.booking(site, LEARNER, accepted, "accepted", MENTOR)
    print("PASS prior and foreign request IDs rejected on new holds and bound retries", flush=True)
    fourth = offer()
    run(site, OTHER, fourth, "revoke", skill)
    tutor = peer.read(site, MENTOR)
    require(tutor["skills"][skill]["state"] == "revoked" and not tutor["slots"]
            and set(tutor["bookings"]) == {declined, accepted}, "revocation left an offer or added a booking")
    peer.booking(site, LEARNER, declined, "declined", MENTOR)
    peer.booking(site, LEARNER, accepted, "cancelled", MENTOR)
    peer.post(site, LEARNER, peer.command("accept", accepted), (409,))
    peer.post(site, OTHER, peer.command("hold", slot=fourth), (409,))
    require(all(not peer.read(site, uid)["slots"] for uid in UI_PAIR)
            and not peer.read(site, OTHER)["bookings"], "old screen could schedule after revocation")
    require(help192.active(site, OTHER)[peer.TOPIC] == fresh, "mentor revocation withdrew a student's request")
    require(peer.tickets(site) == original, "peer appointment changed campus tickets")
    print("PASS withdrawn request, renewed consent, revoked mentor, six original ticket histories unchanged",
          flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="compile only, without starting a server")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="mobile200-") as output:
        run = compile_probe(output)
        print("PASS Android PeerOfferProbe compiled on JVM", flush=True)
        if not options.offline:
            with patch.object(fixture, "checks", lambda port, vault: verify(port, vault, run)):
                fixture.isolated()


if __name__ == "__main__":
    main()
