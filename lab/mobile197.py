"""Android HTTP transport on the JVM. No emulator, hardware or existing service is used.

python -B lab/mobile197.py            # compile, offline checks, temporary H2 + Tomcat
python -B lab/mobile197.py --offline  # compile and validate models only, no server
"""

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch
from uuid import UUID

import psutil

import help192
import peer193 as peer
import plan_save175 as fixture
import study194
from plan_save175 import ROOT, require
from rounds188 import Campus, UI_PAIR


def compile_probes(output, env):
    tools = Path(os.getenv("CAMPUS_ANDROID_TOOLS", ".runtime/android-tools"))
    jar = tools / "json.jar"
    require(hashlib.sha256(jar.read_bytes()).hexdigest() ==
            "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed",
            "verified org.json 20240303 required")
    sources = ["Api", "HelpApi", "PeerApi", "StudyRoomState", "HelpCrop"]
    probes = ["HelpApiTest", "HelpProbe", "StudyRoomStateTest", "StudyRoomProbe"]
    subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-proc:none", "-cp", str(jar),
                    "-d", output, "android/tools/HelpCropProbe.java", *(f"android/src/{name}.java" for name in sources),
                    *(f"android/tests/{name}.java" for name in probes)],
                   cwd=ROOT, env=env, check=True, timeout=60)
    cp = os.pathsep.join([output, str(jar)])

    def run(name, *args):
        subprocess.run(["java", "-cp", cp, "app.campusmind.mobile." + name, *map(str, args)],
                       cwd=ROOT, env=env, check=True, timeout=90)

    return run


def synthetic_times(site, slot, contexts, follow_up=False):
    # Only target the H2 child of this script matching its own temporary directory.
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
            "exactly one private H2 port required")
    url = f"jdbc:h2:tcp://127.0.0.1:{ports.pop()}/./campus;MODE=MySQL;DATABASE_TO_LOWER=TRUE;IFEXISTS=TRUE"
    jar = os.getenv("CM_H2", Path.home() / ".m2/repository/com/h2database/h2/2.2.224/h2-2.2.224.jar")
    key = UUID(slot["id"])
    ids = ",".join(f"'{UUID(c['booking'])}'" for c in contexts.values())
    now = int(peer.read(site, study194.MENTOR)["now"])
    start = now - (30 * 3600 if follow_up else 60)
    sql = [
        f"UPDATE peer_slot SET starts={start} WHERE id='{key}' AND closed=0 "
        f"AND (SELECT COUNT(*) FROM peer_booking WHERE slot='{key}' AND state='accepted' AND id IN ({ids}))=3",
        f"UPDATE peer_booking SET expires={start-1} WHERE slot='{key}' AND state='accepted' AND id IN ({ids})"
    ]
    if follow_up:
        # Two independent synthetic cases. No change to the machine clock or answer contents.
        for uid, hours in zip(UI_PAIR, (21, 29)):
            booking = UUID(contexts[uid]["booking"])
            sql.append(f"UPDATE study_probe SET first_at={now-hours*3600} WHERE context_id='{booking}' "
                       f"AND student='{uid}' AND first_at IS NOT NULL AND next_at IS NULL")
    subprocess.run(["java", "-cp", str(jar), "org.h2.tools.Shell", "-url", url, "-user", "sa",
                    "-password", "", "-sql", ";".join(sql)], check=True, timeout=25, stdout=subprocess.DEVNULL)
    for student, context in contexts.items():
        row = peer.booking(site, student, context["booking"], "ended" if follow_up else "accepted", study194.MENTOR)
        require(row["starts"] == start and row["expires"] < start, "synthetic appointment time update failed")
    print("SIMULATED H2 timestamps:", "21h open and 29h missed" if follow_up else "session started 60s ago",
          flush=True)


def verify(port, vault, run):
    site = Campus(port, vault)
    original = peer.tickets(site)
    run("HelpProbe", vault.parent, port)
    require(all(not help192.active(site, uid) for uid in UI_PAIR), "mobile help was not cleared")
    # Use two built-in students with generated fixture logins, plus the third learner from study194.
    with patch.object(study194, "B", UI_PAIR[1]):
        slot, contexts = study194.reserve(site)
    synthetic_times(site, slot, contexts)

    def room(uid, mode):
        run("StudyRoomProbe", vault.parent, port, uid, study194.MENTOR, contexts[uid]["booking"], mode)

    for uid in UI_PAIR:
        room(uid, "initial")
    synthetic_times(site, slot, contexts, follow_up=True)
    room(UI_PAIR[0], "next")
    room(UI_PAIR[1], "missed")
    for uid, stage in zip(UI_PAIR, ("complete", "missed")):
        view = study194.post(site, uid, contexts[uid])
        require(view["test"]["stage"] == stage, "retest state disagrees with the mobile receipt")
        require("test" not in study194.post(site, study194.MENTOR, contexts[uid]), "private results leaked")
    require(peer.tickets(site) == original, "mobile study modified original tickets")
    print("PASS independent HTTP verification of private results, original tickets unchanged", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="compile and run model assertions only")
    args = parser.parse_args()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(
        ("CAMPUS_", "AI_", "DASHSCOPE", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
    with tempfile.TemporaryDirectory(prefix="mobile197-") as output:
        run = compile_probes(output, env)
        run("HelpCropProbe")
        run("HelpApiTest")
        run("StudyRoomStateTest")
        if not args.offline:
            with patch.object(fixture, "checks", lambda port, vault: verify(port, vault, run)):
                fixture.isolated()


if __name__ == "__main__":
    main()
