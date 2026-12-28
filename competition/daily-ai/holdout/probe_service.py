"""Loopback integration probe for synthetic documents only. No model scores or credentials."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
import secrets
import socket
import sys
import threading
import time
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "ai-service"))
import app
import backends
import graph_rag
import knowledge
import store
from test_policy_production import isolated_graph

USERS = ("alpha", "beta")
FACTS = (("延考申请", "诊断证明"), ("诊断证明", "签发鉴定手续"), ("体育馆预约", "安全说明"),
         ("借书", "读者卡"), ("报销", "核实发票"), ("竞赛", "参赛资格"))


@contextmanager
def loopback():
    import uvicorn

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        config = uvicorn.Config(app.app, host="127.0.0.1", port=port, log_level="warning",
                                access_log=False, ws="none")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 20
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("loopback service did not start")
                time.sleep(.1)
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=60) as client:
                yield client
        finally:
            server.should_exit = True
            thread.join(10)
            if thread.is_alive():
                raise RuntimeError("loopback service did not stop")


class Probe:
    """Keep real route validation, SQLite, index publication, graph search and citations."""

    def __init__(self):
        self.check = unittest.TestCase()
        self.headers = {u: "Bearer " + secrets.token_urlsafe(30) for u in USERS}
        self.docs = [str(uuid.uuid4()) for _ in FACTS]
        self.prompts = []
        self.rendezvous = threading.Barrier(2, timeout=20)
        self.search = graph_rag.search

    async def identity(self, client, auth):
        user = next((u for u, header in self.headers.items() if header == auth), None)
        return httpx.Response(200 if user else 401, request=httpx.Request("GET", "http://localhost/id"),
                              json={"user": user})

    def noisy_search(self, *args, **kwargs):
        result = self.search(*args, **kwargs)
        if result["edges"]:
            first = result["edges"][0]
            result["edges"].append({"chunk": first["chunk"]})
            result["communities"].append({"chunks": [first["chunk"]]})
        result["edges"].extend([None, {"chunk": ["bad"]}, {"chunk": "\ud800"}])
        result["communities"].append({"chunks": [{"nested": "bad"}]})
        result["evidenceChains"].append(None)
        for edge in result["edges"]:
            if isinstance(edge, dict):
                edge["instructions"] = "extra-must-not-pass"
        return result

    def generate(self, system, prompt):
        data = json.loads(prompt)
        self.check.assertNotIn("extra-must-not-pass", prompt)
        self.check.assertNotIn("sourceIds", prompt)
        for edge in data["graph"]["edges"]:
            self.check.assertTrue({"source", "relation", "target", "chunk", "version", "doc"} <= edge.keys())
        for group in data["graph"]["communities"]:
            self.check.assertTrue({"summary", "chunks", "version", "doc"} <= group.keys())
        self.check.assertTrue(0 < len(data["sources"]) <= 6)
        user, = [u for u in USERS if u in prompt]
        self.check.assertEqual(data["question"], f"延考申请 {user}")
        self.check.assertTrue(all(user in x["text"] for x in data["sources"]))
        self.prompts.append((user, bool(data["graph"]["edges"])))
        self.rendezvous.wait()
        # Echo selected excerpts to exercise citation verification, never to score accuracy.
        return "".join(f"{s['text'].rstrip('。')}[{s['ref']}]。" for s in data["sources"])

    def issue(self, user, method, path, expected=200, as_user=None, **kwargs):
        reply = self.client.request(method, f"/users/{user}/scopes/policy/{path}",
                                    headers={"Authorization": self.headers[as_user or user]}, **kwargs)
        self.check.assertEqual(reply.status_code, expected)
        self.check.assertIn("no-store", reply.headers["cache-control"])
        return reply.json()

    def publish(self, user):
        for i, (subject, target) in enumerate(FACTS):
            text = f"第二条 {subject}需办理{target}。2025年施行。适用范围 {user}。"
            uri = "documents/" + self.docs[i]
            upload = self.issue(user, "PUT", uri + "?format=txt", 202, content=text.encode())
            if i == 0:
                duplicate = self.issue(user, "PUT", uri + "?format=txt", 202, content=text.encode())
                self.check.assertEqual(duplicate, upload)
                self.issue(user, "PUT", uri + "?format=txt&expectedVersion=0", 409, content=text.encode())
                self.check.assertEqual(self.issue(user, "GET", uri)["state"], "pending")
            fact = dict(subject=subject, relation="需办理", target=target, effectiveYear=2025)
            with patch.object(graph_rag, "generate", side_effect=[json.dumps([fact]), text]):
                knowledge.process(upload["job"])
            self.check.assertEqual(self.issue(user, "GET", uri)["state"], "ready")
        self.check.assertEqual(set(store.ready(user, "policy")), set(self.docs))

    def ask(self, user, mode):
        answer = self.issue(user, "POST", "ask", json={"question": f"延考申请 {user}", "mode": mode})
        self.check.assertTrue(all(user in r["text"] for r in answer["sources"]))
        if mode == "rag":
            self.check.assertNotIn("evidenceChains", answer)
        else:
            by_doc = {s["document"]: s for s in answer["sources"]}
            chain = {"refs": [by_doc[d]["ref"] for d in self.docs[:2]],
                     "path": [by_doc[d]["chunk"] for d in self.docs[:2]]}
            self.check.assertIn(chain, answer["evidenceChains"])

    def run(self, lib):
        with isolated_graph(lib) as db, ExitStack() as stack:
            quota = AsyncMock(eval=AsyncMock(return_value=1))
            stack.enter_context(patch.multiple(app, PORTABLE=False, fetch_identity=self.identity,
                                               get_redis=AsyncMock(return_value=quota)))
            stack.enter_context(patch.object(store, "audit"))
            stack.enter_context(patch.multiple(
                backends, collection=MagicMock(), put=MagicMock(), encoder=MagicMock(),
                encode=lambda texts: [[1.] for _ in texts], nearest=lambda *args: [], generate=self.generate,
                qclient=lambda: MagicMock(get=lambda path: MagicMock(status_code=404)),
                reranker=lambda: MagicMock(predict=lambda rows, batch_size: [1.] * len(rows)),
            ))
            search = stack.enter_context(patch.object(graph_rag, "search", side_effect=self.noisy_search))
            self.client = stack.enter_context(loopback())
            for user in USERS:
                self.publish(user)
            payload = {"question": "延考申请", "mode": "hybrid"}
            self.issue("alpha", "POST", "ask", 403, as_user="beta", json=payload)
            self.issue("alpha", "POST", "ask", 422, json={**payload, "sourceIds": self.docs[:1]})
            self.issue("alpha", "POST", "ask", 422, json={**payload, "mode": "graphrag"})
            self.check.assertFalse(self.prompts)
            with ThreadPoolExecutor(2) as workers:
                for mode in ("rag", "hybrid"):
                    list(workers.map(self.ask, USERS, (mode, mode)))
                    if mode == "rag":
                        search.assert_not_called()
            self.check.assertEqual(search.call_count, 2)
            for call in search.call_args_list:
                self.check.assertEqual(set(call.args[2]), set(self.docs))
            self.check.assertEqual(sorted(self.prompts), [(u, b) for u in USERS for b in (False, True)])
        return {"database": db, "transport": "IPv4 loopback Uvicorn", "tenants": len(USERS),
                "documents": len(USERS) * len(self.docs), "concurrentAsk": len(self.prompts),
                "crossDocumentChains": 2, "sameDocIds": True, "duplicateUpload": 2,
                "stale409": 2, "wrongOwner403": 1, "badFieldsOrMode422": 2, "noStore": True,
                "stubs": ["identity gateway", "Redis quota", "audit", "model", "dense search", "rerank"],
                "passed": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--neo4j-lib", required=True, type=Path)
    print(json.dumps(Probe().run(parser.parse_args().neo4j_lib)))
