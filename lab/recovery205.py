"""Exercise two independent portable H2 installations and a version rollback on disposable data."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib import request
import uuid
import xml.etree.ElementTree as ET
import zipfile

import psutil
from plan_save175 import BLOCKED, PLAN, ROOT, NoRedirect, call, require

HELP = "/study-help.jsp"
SOURCES = [
    "local_run.py", "portable_accounts.py", "local-schema.sql", "target/ROOT.war",
    "lab/seed_campus.py", "src/main/resources/demo-accounts.tsv", "src/main/webapp/assets/campus-landmarks.json",
    *("lab/" + sql + ".sql" for sql in ("change-schema", "attendance", "student-chat", "spring-phase2",
                                      "shifts", "preparation", "forum", "venue-migration")),
    *("src/main/webapp/assets/event-posters/" + p + "-0.jpg" for p in ("sky", "workshop", "nature", "photo")),
]


def checksum(path):
    with path.open("rb") as fp:
        h = hashlib.sha256()
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def stage(source, path):
    source = source.resolve(strict=True)
    for name in SOURCES:
        src = source / name
        require(src.is_file() and src.resolve().is_relative_to(source), "incomplete release: " + name)
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, path / name)
    war = path / "target/ROOT.war"
    with zipfile.ZipFile(war) as z:
        meta = dict(line.split("=", 1) for line in z.read("WEB-INF/release.properties").decode().splitlines() if "=" in line)
        require("ui-dist/assets/" + meta["ui"] in z.namelist(), "WAR missing declared frontend")
    meta["sha256"] = checksum(war)
    print("WAR", meta["build"], meta["sha256"], flush=True)
    return path, meta


def ports():
    result = []
    while len(result) < 3:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
            if port not in BLOCKED and port not in result:
                result.append(port)
    return result


def environment(folder):
    names = {"SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "JAVA_HOME",
             "LANG", "LC_ALL", "TZ", "PROGRAMFILES", "PROGRAMFILES(X86)"}
    env = {k: v for k, v in os.environ.items() if k.upper() in names}
    env.update(AI_PROVIDER="disabled", CAMPUS_SECRET_DIR=str(folder / "unconfigured"),
               CAMPUS_ATTENDANCE_ENV="synthetic205", PYTHONDONTWRITEBYTECODE="1",
               TEMP=str(folder), TMP=str(folder), TMPDIR=str(folder))
    return env


class Department:
    def __init__(self, folder, release, args):
        app, self.meta = release
        self.folder, self.args = folder, args
        folder.mkdir()
        self.data = folder / "data"
        self.data.mkdir()
        self.accounts = self.data / "private-accounts.json"
        self.env = environment(folder)
        self.app = app

    def tool(self, name, *args):
        proc = subprocess.run(["java", "-cp", str(self.args.h2), "org.h2.tools." + name, *args],
                              env=self.env, cwd=self.folder, capture_output=True, timeout=45)
        require(proc.returncode == 0 and b"Error:" not in proc.stdout, "isolated H2 " + name + " failed")

    def restore(self, archive, digest, vault):
        require(not any(self.data.iterdir()), "restore target must be empty")
        require(checksum(archive) == digest, "backup digest mismatch")
        with zipfile.ZipFile(archive) as z:
            require(z.namelist() == ["campus.mv.db"] and z.testzip() is None, "invalid portable H2 backup")
            before = hashlib.sha256(z.read("campus.mv.db")).hexdigest()
        self.tool("Restore", "-file", str(archive), "-dir", str(self.data))
        require(checksum(self.data / "campus.mv.db") == before, "restored MVStore bytes differ")
        # Synthetic passwords are not included in the database archive. Keep separately, never log.
        shutil.copyfile(vault, self.accounts)
        print("PASS restored into empty directory; MVStore matches backup byte-for-byte", flush=True)

    def backup(self):
        # Resolve the H2 endpoint only from this launcher's own H2 child and its private baseDir.
        servers = []
        for child in self.parent.children():
            cmd = child.cmdline()
            if "org.h2.tools.Server" in cmd and "-baseDir" in cmd and Path(cmd[cmd.index("-baseDir")+1]) == self.data:
                servers.append((child, int(cmd[cmd.index("-tcpPort")+1])))
        require(len(servers) == 1, "cannot identify dedicated H2 process")
        server, port = servers[0]
        require(server.is_running() and port not in BLOCKED, "unexpected H2 endpoint")
        archive = self.folder / "snapshot.zip"
        url = f"jdbc:h2:tcp://127.0.0.1:{port}/./campus;MODE=MySQL;DATABASE_TO_LOWER=TRUE;IFEXISTS=TRUE"
        path = archive.as_posix().replace("'", "''")
        self.tool("Shell", "-url", url, "-user", "sa", "-password", "", "-sql", "BACKUP TO '" + path + "';")
        require(archive.is_file() and archive.stat().st_size > 0, "H2 produced no backup")
        return archive, checksum(archive), self.accounts

    @contextlib.contextmanager
    def running(self):
        p, rmi, service = ports()
        self.port = p
        cmd = [sys.executable, "-B", "local_run.py", "--tomcat", str(self.args.tomcat), "--h2", str(self.args.h2),
               "--data", str(self.data), "--port", str(p), "--rmi-port", str(rmi), "--rmi-service-port", str(service)]
        opts = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session":True}
        process = subprocess.Popen(cmd, cwd=self.app, env=self.env, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.STDOUT, **opts)
        self.parent = psutil.Process(process.pid)
        started = time.monotonic()
        try:
            while time.monotonic() - started < 200:
                require(process.poll() is None, "isolated launcher exited: " + self.folder.name)
                try:
                    if isinstance(call(p, "/api/board")[1]["events"], list):
                        break
                except (OSError, AssertionError, ValueError, KeyError):
                    pass
                time.sleep(.35)
            else:
                raise TimeoutError("Tomcat startup timeout")
            op = request.build_opener(request.ProxyHandler({}), NoRedirect())
            with op.open(f"http://127.0.0.1:{p}/", timeout=10) as response:
                require(self.meta["ui"].encode() in response.read(), "served frontend does not match WAR")
            auth = json.loads(self.accounts.read_text("utf-8-sig"))["s001"]
            self.token = call(p, "/api/auth/login", form={"user":"s001", "password":auth})[1]["token"]
            require(self.get("/api/state")["mode"] == "本机集成", "portable profile required")
            reply = self.get(HELP, {"action":"diagnose", "text":"两节课接在一起去不了", "consent":1})
            require(reply["mode"] == "manual", "cloud disabled fallback missing")
            print("PASS", self.folder.name, self.meta["build"], "served UI, login, H2, no-cloud fallback",
                  round(time.monotonic()-started, 1), "s", flush=True)
            yield self
        finally:
            if process.poll() is None:
                owned = [self.parent, *reversed(self.parent.children(recursive=True))]
                for child in owned:
                    with contextlib.suppress(psutil.NoSuchProcess):
                        child.terminate()
                _, live = psutil.wait_procs(owned, timeout=8)
                for child in live:
                    with contextlib.suppress(psutil.NoSuchProcess):
                        child.kill()
                require(not psutil.wait_procs(live, timeout=5)[1], "owned processes did not exit")
            process.wait(timeout=10)

    def get(self, path, body=None):
        return call(self.port, path, self.token, body)[1]

    def add(self, topic):
        rid = str(uuid.uuid4())
        row = self.get(HELP, dict(action="request", id=rid, channel="peer", topic=topic, consent=1))
        require(row["id"] == rid and row["topic"] == topic, "incorrect private write")

    def save(self, event):
        plan = self.get(PLAN)
        live = next(e for e in self.get("/api/state")["events"] if e["id"] == event)
        updated = self.get(PLAN, {"revision":plan["revision"], "ids":str(event), "versions":str(live["revision"])})
        require(updated["revision"] == plan["revision"]+1 and updated["saved"][0]["id"] == event, "plan write")

    def snapshot(self):
        plan = self.get(PLAN)
        tickets = self.get("/api/state")["mine"]
        return {"revision":plan["revision"], "saved":plan["saved"],
                "requests":sorted(self.get(HELP)["items"], key=lambda row:row["id"]),
                "tickets":sorted((t["ticket_id"],t["event_id"],t["state"],t["expires"]) for t in tickets)}

    def empty(self):
        now = self.snapshot()
        require(now["revision"] == 0 and not now["saved"] and not now["requests"], "unused teaching fixture required")


def verify(root, args):
    old = stage(args.previous, root / "old")
    new = stage(args.current, root / "new")
    require(old[1]["build"] != new[1]["build"] and old[1]["ui"] != new[1]["ui"], "two distinct builds required")
    a = Department(root / "A-original", old, args)
    b = Department(root / "B-independent", new, args)
    with b.running():
        b.empty()
        b.add("literature")
        b.save(4)
        other = b.snapshot()
        with a.running():
            a.empty()
            a.add("boundary")
            a.save(1)
            original = a.snapshot()
            for source, dest in ((a,b),(b,a)):
                call(dest.port, HELP, source.token, expected=(401,403))
            require(b.snapshot() == other and original != other, "cross-department write")
            print("PASS two same-name students, independent records and bidirectional token rejection", flush=True)
            checkpoint = a.backup()
            a.add("travel")
            require(a.snapshot() != original, "post-backup mutation missing")
        upgraded = Department(root / "A-restored", new, args)
        upgraded.restore(*checkpoint)
        with upgraded.running():
            require(upgraded.snapshot() == original, "pre-upgrade state not restored")
            upgraded.add("containment")
            upgraded.save(3)
            recent = upgraded.snapshot()
            require(recent != original and len(recent["requests"]) == 2, "upgraded write")
            latest = upgraded.backup()
        rollback = Department(root / "A-old-app", old, args)
        rollback.restore(*latest)
        with rollback.running():
            require(rollback.snapshot() == recent, "old application lost newer rows")
            print("PASS old WAR on a copy of the upgraded H2 preserved new writes", flush=True)
        both = Department(root / "A-old-both", old, args)
        both.restore(*checkpoint)
        with both.running():
            require(both.snapshot() == original, "old application plus pre-upgrade restore")
            require(b.snapshot() == other, "independent department changed during rollback")
            print("PASS full rollback to the pre-upgrade plan, requests and tickets; B unchanged", flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--previous", type=Path, required=True, help="previous release checkout with its built target/ROOT.war")
    cli.add_argument("--current", type=Path, required=True, help="next release checkout with its built target/ROOT.war")
    cli.add_argument("--tomcat", type=Path, default=Path(os.getenv("CM_TOMCAT", ROOT.parent/"tomcat/apache-tomcat-10.1.34")))
    cli.add_argument("--h2", type=Path, default=Path(os.getenv("CM_H2", Path.home()/".m2/repository/com/h2database/h2/2.2.224/h2-2.2.224.jar")))
    args = cli.parse_args()
    args.tomcat, args.h2 = args.tomcat.resolve(strict=True), args.h2.resolve(strict=True)
    conf = args.tomcat / "conf"
    require(not any((conf / name).exists() for name in ("campus.properties","library.port")), "use clean Tomcat")
    server = ET.parse(conf / "server.xml").getroot()
    require(server.get("port") == "8005" and [n.get("port") for n in server.iter("Connector")] == ["8080"],
            "use stock Tomcat connector settings")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="cm205-") as tmp:
        verify(Path(tmp).resolve(), args)
    print("PASS scratch data and test processes removed,", round(time.monotonic()-started, 1), "s")


if __name__ == "__main__":
    main()
