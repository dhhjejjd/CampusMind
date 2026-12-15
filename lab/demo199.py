"""Seven synthetic accounts, six authenticated roles and an anonymous public board.

Run on a fresh loopback Tomcat, H2 and portable library. See docs/DEMO199.md.
"""

import argparse
from contextlib import suppress
from dataclasses import dataclass
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib import error, parse, request
from uuid import uuid4

import plan_save175 as fixture
from plan_save175 import ROOT, require


ACCOUNTS = {
    "s001": ("student", "钟楼", "星河馆", "我的排期练习", "边界判断示例"),
    "s002": ("student", "竹园", "云桥", "自习与排练", "相邻时段示例"),
    "club": ("club", "清溪厅", "松风阁", "社团答疑排班", "主持人交接示例"),
    "admin": ("admin", "映月轩", "白鹭厅", "活动审批核对", "场地复核示例"),
    "gate": ("gate", "枫亭", "观山台", "签到值班交接", "入场安排示例"),
    "operations": ("system", "远航楼", "晨曦院", "服务巡检窗口", "例行维护示例"),
    "reviewer": ("auditor", "青杉堂", "海棠苑", "抽查日程", "回执复核示例"),
}
LIBRARY = "/api/knowledge"
SCOPES = ("personal", "demo")


@dataclass(frozen=True)
class Document:
    owner: str
    scope: str
    name: str
    marker: str
    text: str
    id: str

    @property
    def path(self):
        return f"{LIBRARY}/{self.scope}/{self.id}"


def samples():
    result = {}
    for uid, (_, here, there, note, example) in ACCOUNTS.items():
        for scope, name, marker, sentence in (
            ("personal", note, here, "14:00 到 15:00 的安排结束后，下一段从 15:00 开始。只看时间，两段首尾相接。"),
            ("demo", example, there, "把后一段起点改到 14:59，两段就重叠一分钟。若仍从 15:00 开始，换场路程需另行核对。"),
        ):
            text = f"合成资料 · {name}\n{marker}的时间区间练习。{sentence}"
            result[uid, scope] = Document(uid, scope, name + ".txt", marker, text, str(uuid4()))
    return result


class Demo:
    def __init__(self, port, vault):
        require(vault.name == "private-accounts.json" and vault.parent.name.startswith("cm175-")
                and 1024 < port < 65536 and port not in fixture.BLOCKED, "temporary fixture required")
        self.port, self.vault = port, vault
        self.base = f"http://127.0.0.1:{port}"
        self.docs = samples()
        self.tokens = {}
        self.http = request.build_opener(request.ProxyHandler({}), fixture.NoRedirect())

    def login(self):
        credentials = json.loads(self.vault.read_text("utf-8-sig"))
        for uid, (role, *_) in ACCOUNTS.items():
            login = fixture.call(self.port, "/api/auth/login", form={"user": uid, "password": credentials[uid]})[1]
            self.tokens[uid] = login["token"]
            me = fixture.call(self.port, "/api/auth/me", self.tokens[uid])[1]
            require((me["user"], me["effective"], me["role"]) == (uid, uid, role), "unexpected demo role")
        state = fixture.call(self.port, "/api/state", self.tokens["s001"])[1]
        require(state["mode"] == "本机集成", "local H2 profile required")
        require((self.vault.parent / "library/manifest.db").is_file(), "private portable index missing")

    def logout(self):
        for token in self.tokens.values():
            with suppress(Exception):
                fixture.call(self.port, "/api/auth/logout", token, {})
        self.tokens.clear()

    def call(self, uid, path, body=None, status=200, raw=False):
        headers = {"Authorization": "Bearer " + self.tokens[uid]} if uid else {}
        method = "GET"
        if isinstance(body, bytes):
            method = "PUT"
            headers["Content-Type"] = "application/octet-stream"
        elif body is not None:
            method = "POST"
            headers["Content-Type"] = "application/json"
            body = json.dumps(body).encode("utf8")
        req = request.Request(self.base + path, body, headers, method=method)
        try:
            response = self.http.open(req, timeout=20)
        except error.HTTPError as exc:
            response = exc
        with response:
            require(response.status == status, f"{method} {path.split('?')[0]} returned {response.status}, expected {status}")
            require("no-store" in response.headers.get("Cache-Control", ""), "private library response was cacheable")
            return response.read() if raw else json.load(response)

    def seed(self):
        for uid in ACCOUNTS:
            require(self.call(uid, LIBRARY) == [], "refusing to seed a non-empty library")
        for doc in self.docs.values():
            query = parse.urlencode(dict(expectedVersion=0, format="txt", name=doc.name))
            ack = self.call(doc.owner, doc.path + "?" + query, doc.text.encode("utf8"), 202)
            require(ack["document"] == doc.id and ack["version"] == 1, "unexpected import acknowledgement")
        deadline = time.monotonic() + 40
        pending = set(ACCOUNTS)
        while pending and time.monotonic() < deadline:
            for uid in tuple(pending):
                rows = self.call(uid, LIBRARY)
                expected = {(d.scope, d.id, d.name) for d in self.docs.values() if d.owner == uid}
                require(len(rows) == 2 and {(r["scope"], r["id"], r["name"]) for r in rows} == expected,
                        "file list escaped its owner")
                require(all(r["portable"] and r["state"] != "failed" for r in rows), "portable import failed")
                if all(r["state"] == "ready" for r in rows):
                    pending.remove(uid)
            if pending:
                time.sleep(.5)
        require(not pending, "portable index timeout")
        print("PASS seven accounts, six authenticated roles, fourteen isolated synthetic documents", flush=True)

    def private(self, doc, payload):
        text = json.dumps(payload, ensure_ascii=False)
        require(all(d.id not in text and d.marker not in text for d in self.docs.values() if d != doc),
                "foreign document reference or passage")

    def exercise(self, doc, other):
        uid = doc.owner
        preview = self.call(uid, doc.path + "/preview")
        self.private(doc, preview)
        refs = preview["sources"]
        require(refs and all(r["document"] == doc.id and r["version"] == 1 for r in refs)
                and doc.marker in refs[0]["text"], "owner preview lacks its own source")
        download = self.call(uid, doc.path + "?download=true", raw=True)
        require(download == doc.text.encode("utf8"), "download did not round-trip")
        # A foreign account and a different scope must both look like a missing UUID.
        missing = f"{LIBRARY}/{doc.scope}/{uuid4()}/preview"
        cross = self.docs[other, doc.scope]
        opposite = self.docs[uid, "personal" if doc.scope == "demo" else "demo"]
        absent = self.call(uid, missing, status=404, raw=True)
        for hidden in (cross, opposite):
            path = f"{LIBRARY}/{doc.scope}/{hidden.id}"
            require(self.call(uid, path + "/preview", status=404, raw=True) == absent,
                    "foreign and missing preview responses differ")
            self.call(uid, path + "?download=true", status=404, raw=True)

        def ask(query):
            reply = self.call(uid, "/api/ai/chat",
                              dict(scope=doc.scope, mode="rag", question=query, workflow=False))
            self.private(doc, reply)
            return reply

        answer = ask("时间区间")
        require(doc.marker in answer["answer"] and answer["sources"]
                and all(r["document"] == doc.id for r in answer["sources"]), "incorrect source in local retrieval")
        for hidden in (cross, opposite):
            require(ask(hidden.marker)["sources"] == [], "hidden keyword returned a passage")
        for marker in (cross.marker, opposite.marker):
            query = parse.urlencode(dict(scope=doc.scope, q=marker))
            hidden_graph = self.call(uid, "/api/ai/graph?" + query)
            require(not any(hidden_graph[k] for k in ("edges", "nodes", "links", "communities")),
                    "hidden keyword returned graph data")
        graph = self.call(uid, "/api/ai/graph?scope=" + doc.scope)
        self.private(doc, graph)
        node_ids = {node["id"] for node in graph["nodes"]}
        require(graph["portable"] and len(node_ids) >= 2 and graph["links"]
                and all(node["document"] == doc.id for node in graph["nodes"])
                and all(link["source"] in node_ids and link["target"] in node_ids and link["chunk"]
                        for link in graph["links"]), "document graph escaped its partition")

    def verify(self):
        users = list(ACCOUNTS)
        for index, uid in enumerate(users):
            for scope in SCOPES:
                self.exercise(self.docs[uid, scope], users[(index + 1) % len(users)])
        print("PASS both scopes: previews, downloads, local answers, graphs, neutral 404 for hidden sources", flush=True)
        require(isinstance(fixture.call(self.port, "/api/board")[1]["events"], list), "public board unavailable")
        sample = self.docs["s001", "personal"]
        for path in (LIBRARY, sample.path + "/preview", sample.path + "?download=true", "/api/ai/graph?scope=personal"):
            self.call(None, path, status=401, raw=True)
        self.call(None, "/api/ai/chat", dict(scope="personal", mode="rag", question="时间区间", workflow=False),
                  status=401, raw=True)
        print("PASS anonymous board available, all five private operations require login", flush=True)


def child_env():
    # Allow only local runtime configuration. In particular, never inherit a backend URL, key or proxy.
    names = {"PATH", "PATHEXT", "JAVA_HOME", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC",
             "TMP", "TEMP", "TMPDIR", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
             "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA", "LANG", "LC_ALL", "TZ"}
    return {k: v for k, v in os.environ.items() if k.upper() in names}


def library_python():
    override = os.getenv("CAMPUS_LIBRARY_PYTHON")
    existing = ROOT.parent / "campus-ai-check" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    candidates = [Path(override)] if override else [Path(sys.executable), existing]
    for candidate in candidates:
        if not candidate.is_file():
            continue
        probe = subprocess.run([str(candidate), "-B", "-c", "import uvicorn,fastapi,httpx,prometheus_client,pydantic"],
                               env=child_env(), timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if probe.returncode == 0:
            return str(candidate.absolute())
    raise RuntimeError("Set CAMPUS_LIBRARY_PYTHON to the portable library interpreter. See docs/DEMO199.md")


def verify(port, vault, mode):
    demo = Demo(port, vault)
    try:
        demo.login()
        demo.seed()
        demo.verify()
    finally:
        demo.logout()
    if mode == "serve":
        print("Synthetic demo:", demo.base + "/#/login", flush=True)
        print("Local temporary account file (keep private):", vault, flush=True)
        print("Stop with Ctrl+C. Start again for a clean demo.", flush=True)
        while True:
            time.sleep(3)
            fixture.call(port, "/api/board")
    elif mode == "browser":
        env = child_env()
        env.update(CAMPUS_FIXTURE_PORT=str(port), CAMPUS_UI_ACCOUNTS=str(vault))
        if os.getenv("CAMPUS_BROWSER"):
            env["CAMPUS_BROWSER"] = os.environ["CAMPUS_BROWSER"]
        subprocess.run(["node", "lab/knowledge199.cjs"], cwd=ROOT, env=env, check=True, timeout=180)
        if (ROOT / "lab/help201.cjs").is_file():
            subprocess.run(["node", "lab/help201.cjs"], cwd=ROOT, env=env, check=True, timeout=180)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choices = parser.add_mutually_exclusive_group()
    choices.add_argument("--api-only", dest="mode", action="store_const", const="api", help="skip the browser")
    choices.add_argument("--serve", dest="mode", action="store_const", const="serve",
                         help="after API checks, keep the synthetic demo open until Ctrl+C")
    parser.set_defaults(mode="browser")
    args = parser.parse_args()
    interpreter = library_python()

    def launch(cmd, **kwargs):
        require("local_run.py" in cmd and "--data" in cmd and "--native" not in cmd, "portable launcher only")
        data = Path(cmd[cmd.index("--data") + 1])
        conf = Path(cmd[cmd.index("--tomcat") + 1]) / "conf"
        require(not any((conf / name).exists() for name in ("library.port", "campus.properties")),
                "use a clean Tomcat distribution without library.port or campus.properties")
        require(data.name.startswith("cm175-") and not any(data.iterdir()), "empty temporary directory required")
        env = child_env()
        env.update(CAMPUS_LIBRARY_PYTHON=interpreter, CAMPUS_SECRET_DIR=str(data / "unconfigured"),
                   CAMPUS_ATTENDANCE_ENV="synthetic199", PYTHONDONTWRITEBYTECODE="1")
        kwargs["env"] = env
        # Let the parent receive Ctrl+C and clean its own child tree, even while serving.
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        return subprocess.Popen(cmd, **kwargs)

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    server = SimpleNamespace(Popen=launch, DEVNULL=subprocess.DEVNULL, STDOUT=subprocess.STDOUT)
    try:
        with patch.object(fixture, "subprocess", server), patch.object(
                fixture, "checks", lambda port, vault: verify(port, vault, args.mode)):
            fixture.isolated()
    except KeyboardInterrupt:
        print("Stopped disposable demo.")
        if args.mode != "serve":
            raise SystemExit(130)


if __name__ == "__main__":
    main()
