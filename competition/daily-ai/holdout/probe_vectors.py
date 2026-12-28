"""Opt-in local vector-path test on disposable stores. No external generation."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import socket
import subprocess
from tempfile import TemporaryDirectory
import threading
import time
from unittest.mock import AsyncMock, patch

import httpx

from probe_service import Probe, USERS, FACTS, isolated_graph, loopback
import app
import backends
import graph_rag
import knowledge
import store


@contextmanager
def temp_vectors(exe):
    """Own a child process, ports and data. Never connect to configured Qdrant."""
    with TemporaryDirectory(prefix="campus-probe-") as root:
        with socket.socket() as first, socket.socket() as second:
            first.bind(("127.0.0.1", 0))
            second.bind(("127.0.0.1", 0))
            port, grpc = first.getsockname()[1], second.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        state = {"version": None, "portsReleased": False}
        key = secrets.token_urlsafe(32)
        env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "TEMP", "TMP", "WINDIR") if k in os.environ}
        env.update(QDRANT__SERVICE__HOST="127.0.0.1", QDRANT__SERVICE__HTTP_PORT=str(port),
                   QDRANT__SERVICE__GRPC_PORT=str(grpc), QDRANT__SERVICE__API_KEY=key,
                   QDRANT__CLUSTER__ENABLED="false", QDRANT__TELEMETRY_DISABLED="true",
                   QDRANT__STORAGE__STORAGE_PATH=str(Path(root) / "storage"),
                   QDRANT__STORAGE__SNAPSHOTS_PATH=str(Path(root) / "snapshots"))
        with subprocess.Popen([str(exe.resolve(strict=True)), "--disable-telemetry"], env=env,
                              cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            try:
                # Keep child cleanup outside the client context. If client
                # construction or readiness fails, the Qdrant child is still
                # terminated and its port is checked below.
                with httpx.Client(base_url=url, timeout=2, trust_env=False) as client:
                    deadline = time.monotonic() + 30
                    while proc.poll() is None and time.monotonic() < deadline:
                        try:
                            denied = client.get("/collections")
                            if denied.status_code not in (401, 403):
                                raise RuntimeError("unexpected listener or missing authentication")
                            auth = {"api-key": key}
                            result = client.get("/collections", headers=auth).raise_for_status()
                            if result.json()["result"]["collections"]:
                                raise RuntimeError("database is not empty")
                            state["version"] = client.get("/", headers=auth).raise_for_status().json()["version"]
                            break
                        except httpx.TransportError:
                            time.sleep(.2)
                    else:
                        raise RuntimeError("temporary Qdrant unavailable")
                    with patch.dict(os.environ, QDRANT_URL=url, QDRANT_KEY=key,
                                    NO_PROXY="127.0.0.1", no_proxy="127.0.0.1"):
                        backends.qclient.cache_clear()
                        try:
                            yield state
                        finally:
                            backends.qclient().close()
                            backends.qclient.cache_clear()
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=10)
                if proc.poll() is None:
                    raise RuntimeError("temporary Qdrant did not stop")
                for released in (port, grpc):
                    with socket.socket() as probe:
                        probe.bind(("127.0.0.1", released))
                state["portsReleased"] = True


class VectorProbe(Probe):
    def __init__(self):
        super().__init__()
        self.local = threading.local()
        self.traces = []
        self.retrieve = knowledge.retrieve
        self.nearest = backends.nearest
        self.round = 1
        self.query_barrier = threading.Barrier(2)
        self.concurrent = False

    def expected(self, user):
        return {doc: (self.round if i == 1 and user == USERS[0] else 1)
                for i, doc in enumerate(self.docs)}

    def points(self, user):
        return {store.point_id(user, "policy", d, v, 0): (d, v)
                for d, v in self.expected(user).items()}

    def query(self, owner, scope, question, mode):
        if self.concurrent:
            self.query_barrier.wait(timeout=10)
        trace = self.local.trace = dict(user=owner, mode=mode, round=self.round)
        self.check.assertEqual(scope, "policy")
        result = self.retrieve(owner, scope, question, mode)
        self.check.assertEqual(result["manifest"], self.expected(owner))
        self.check.assertEqual({r["chunk"] for r in result["sources"]}, set(self.points(owner)))
        self.check.assertEqual(trace["hits"], len(FACTS))
        self.check.assertEqual(trace["reranked"], len(FACTS))
        final_order = [self.docs.index(row["document"]) for row in result["sources"]]
        self.check.assertEqual(final_order[0], trace["rerankOrder"][0])
        if mode == "rag":
            self.check.assertEqual(final_order, trace["rerankOrder"][:len(final_order)])
        self.check.assertEqual(bool(result["context"]["graph"]["edges"]), mode == "hybrid")
        return result

    def observe_vector(self, name, vector, where, limit):
        trace = self.local.trace
        user = trace["user"]
        self.check.assertEqual(name, backends.DOCS)
        self.check.assertEqual(len(vector), self.dim)
        self.check.assertAlmostEqual(sum(x * x for x in vector), 1., places=4)
        must = {row["key"]: row["match"]["value"] for row in where["must"]
                if isinstance(row, dict) and "key" in row and "match" in row}
        self.check.assertEqual(must, {"owner_uid": user, "scope": "policy"})
        hits = self.nearest(name, vector, where, limit)
        expected = self.points(user)
        self.check.assertCountEqual([h["id"] for h in hits], expected.keys())
        foreign = self.nearest(name, vector, {"must": [
            {"key": "owner_uid", "match": {"value": "foreign"}},
            {"key": "scope", "match": {"value": "policy"}},
        ]}, limit)
        self.check.assertEqual(foreign, [])
        wrong_scope = self.nearest(name, vector, {"must": [
            {"key": "owner_uid", "match": {"value": user}},
            {"key": "scope", "match": {"value": "policy2"}},
        ]}, limit)
        self.check.assertEqual(wrong_scope, [])
        for hit in hits:
            doc, version = expected[hit["id"]]
            self.check.assertEqual(hit["payload"],
                                   dict(owner_uid=user, scope="policy", doc=doc, version=version))
            self.check.assertTrue(math.isfinite(hit["score"]))
        trace.update(hits=len(hits), denseOrder=[self.docs.index(h["payload"]["doc"]) for h in hits])
        return hits

    def observe_scores(self, rows, batch_size):
        trace = self.local.trace
        self.check.assertTrue(all(trace["user"] in text for _, text in rows))
        scores = self.predict(rows, batch_size=batch_size)
        self.check.assertEqual(len(rows), len(scores))
        self.check.assertTrue(all(math.isfinite(x) for x in scores))
        self.check.assertGreater(max(scores), min(scores))
        self.check.assertEqual(batch_size, 4)
        self.check.assertGreater(len(rows), 0)
        target, = [float(s) for s, (_, body) in zip(scores, rows) if "延考申请" in body]
        distractor, = [float(s) for s, (_, body) in zip(scores, rows) if "借书" in body]
        self.check.assertGreater(target, distractor)
        rerank_order = []
        for score, (_, body) in sorted(zip(scores, rows), key=lambda pair: pair[0], reverse=True):
            match = next((i for i, (subject, _) in enumerate(FACTS) if subject in body), None)
            self.check.assertIsNotNone(match)
            rerank_order.append(match)
        trace.update(reranked=len(scores), targetScore=target, distractorScore=distractor,
                     rerankOrder=rerank_order)
        return scores

    def assert_absent_revision(self, owner, doc, version):
        """A failed job must leave no exact-version record in any index."""
        where = {"must": [
            {"key": "owner_uid", "match": {"value": owner}},
            {"key": "scope", "match": {"value": "policy"}},
            {"key": "doc", "match": {"value": doc}},
            {"key": "version", "match": {"value": version}},
        ]}
        result = backends.qcall("POST", f"/collections/{backends.DOCS}/points/scroll",
                                json={"filter": where, "limit": 100, "with_payload": True})
        self.check.assertEqual(result["points"], [])
        facts = graph_rag.run(
            "MATCH (n:CampusKnowledge {owner_uid:$o,scope:$s,doc:$d,version:$v}) "
            "RETURN count(n) AS total", o=owner, s="policy", d=doc, v=version)
        self.check.assertEqual(facts[0]["total"], 0)
        with store.db() as conn:
            row = conn.execute(
                "SELECT count(*) AS total FROM chunk WHERE owner=? AND scope=? AND doc=? AND version=?",
                (owner, "policy", doc, version),
            ).fetchone()
        self.check.assertEqual(row["total"], 0)

    def generate(self, system, prompt):
        trace = self.local.trace
        self.check.assertEqual(system, knowledge.SYSTEM)
        data = json.loads(prompt)
        owner = trace["user"]
        self.check.assertEqual(set(data), {"question", "sources", "graph"})
        for row in data["sources"]:
            self.check.assertEqual((row["document"], row["version"]), self.points(owner)[row["chunk"]])
        changed = self.round == 2 and owner == USERS[0]
        present, absent = ("补充签章", "签发鉴定手续") if changed else ("签发鉴定手续", "补充签章")
        self.check.assertIn(present, prompt)
        self.check.assertNotIn(absent, prompt)
        trace.update(graphFacts=len(data["graph"]["edges"]),
                     promptHash=hashlib.sha256(prompt.encode()).hexdigest(),
                     order=[self.docs.index(s["document"]) for s in data["sources"]])
        self.traces.append(trace)
        return super().generate(system, prompt)

    def update_one(self):
        user = USERS[0]
        uri = "documents/" + self.docs[1] + "?format=txt"
        content = "第二条 诊断证明需办理补充签章。2025年施行。适用范围 alpha。".encode()
        job = self.issue(user, "PUT", uri + "&expectedVersion=1", 202, content=content)
        self.check.assertEqual(job["version"], 2)
        self.issue(user, "PUT", uri + "&expectedVersion=1", 409, content=content)
        self.check.assertEqual(job, self.issue(user, "PUT", uri, 202, content=content))
        fact = dict(subject="诊断证明", relation="需办理", target="补充签章", effectiveYear=2025)
        original_put = backends.put
        def partial_put(name, points):
            original_put(name, points)
            raise RuntimeError("transient vector failure")
        with patch.object(backends, "put", side_effect=partial_put), \
                self.check.assertRaisesRegex(RuntimeError, "transient vector failure"):
            knowledge.process(job["job"])
        self.check.assertNotIn(self.docs[1], store.ready(user, "policy"))
        self.assert_absent_revision(user, self.docs[1], 2)
        def partial_graph(owner, scope, doc, version, rows):
            graph_rag.run(
                "CREATE (:CampusKnowledge {owner_uid:$o,scope:$s,doc:$d,version:$v})",
                o=owner, s=scope, d=doc, v=version)
            raise RuntimeError("transient graph failure")
        with patch.object(graph_rag, "index", side_effect=partial_graph), \
                self.check.assertRaisesRegex(RuntimeError, "transient graph failure"):
            knowledge.process(job["job"])
        self.check.assertNotIn(self.docs[1], store.ready(user, "policy"))
        self.assert_absent_revision(user, self.docs[1], 2)
        with patch.object(graph_rag, "generate", side_effect=[json.dumps([fact]), content.decode()]):
            knowledge.process(job["job"])
        with patch.object(graph_rag, "generate", side_effect=[json.dumps([fact]), content.decode()]):
            knowledge.process(job["job"])

    def snapshot(self):
        expected = {p for user in USERS for p in self.points(user)}
        result = backends.qcall("POST", f"/collections/{backends.DOCS}/points/scroll",
                                json={"limit": 100, "with_payload": True})
        self.check.assertIsNone(result["next_page_offset"])
        self.check.assertCountEqual([p["id"] for p in result["points"]], expected)
        facts = graph_rag.run("MATCH ()-[r:CAMPUS_FACT]->() RETURN r.chunk AS id")
        self.check.assertCountEqual([r["id"] for r in facts], expected)
        with store.db() as conn:
            sqlite_ids = [r["id"] for r in conn.execute("SELECT id FROM chunk")]
            self.check.assertCountEqual(sqlite_ids, expected)
        for user in USERS:
            self.check.assertEqual(store.ready(user, "policy"), self.expected(user))
        self.snapshot_counts = {"qdrant": len(result["points"]), "neo4j": len(facts),
                               "sqlite": len(sqlite_ids)}

    def run_vectors(self, lib, exe):
        self.dim = backends.encoder().get_sentence_embedding_dimension()
        self.check.assertEqual(self.dim, 512)
        self.check.assertEqual(len(graph_rag.semantic_vector("合成问题")), self.dim)
        scorer = backends.reranker()
        self.predict = scorer.predict
        with temp_vectors(exe) as vector_state, isolated_graph(lib) as db, \
                patch.multiple(app, PORTABLE=False, fetch_identity=self.identity,
                               get_redis=AsyncMock(return_value=AsyncMock(eval=AsyncMock(return_value=1)))), \
                patch.object(backends, "generate", self.generate), \
                patch.object(knowledge, "retrieve", self.query), \
                patch.object(backends, "nearest", self.observe_vector), \
                patch.object(scorer, "predict", self.observe_scores), \
                patch.object(graph_rag, "search", wraps=self.search) as search, \
                loopback() as self.client, ThreadPoolExecutor(2) as workers:
            for user in USERS:
                self.publish(user)
            payload = {"question": "延考申请", "mode": "hybrid"}
            self.issue("alpha", "POST", "ask", 403, as_user="beta", json=payload)
            self.issue("alpha", "POST", "ask", 422, json={**payload, "sourceIds": self.docs[:1]})
            self.check.assertFalse(self.traces)
            self.concurrent = True
            for self.round in (1, 2):
                if self.round == 2:
                    self.update_one()
                self.snapshot()
                for mode in (("rag", "hybrid") if self.round == 1 else ("hybrid", "rag")):
                    before = search.call_count
                    list(workers.map(self.ask, USERS, (mode, mode)))
                    self.check.assertEqual(search.call_count - before, 2 if mode == "hybrid" else 0)
            self.concurrent = False
            self.check.assertEqual(len(self.traces), 8)
            hashes = {(t["round"], t["user"], t["mode"]): t["promptHash"] for t in self.traces}
            for user in USERS:
                for stage in (1, 2):
                    self.check.assertNotEqual(hashes[stage, user, "rag"], hashes[stage, user, "hybrid"])
            for mode in ("rag", "hybrid"):
                self.check.assertEqual(hashes[1, "beta", mode], hashes[2, "beta", mode])
                self.check.assertNotEqual(hashes[1, "alpha", mode], hashes[2, "alpha", mode])
        model_hashes = {}
        for name in ("EMBED_MODEL", "RERANK_MODEL"):
            config = Path(os.environ[name]) / "config.json"
            model_hashes[name] = hashlib.sha256(config.read_bytes()).hexdigest()
        return {"kind": "synthetic-vector-isolation", "documentsPerTenant": len(self.docs),
                "database": db, "qdrant": vector_state["version"],
                "portsReleased": vector_state["portsReleased"],
                "modelConfigSha256": model_hashes, "dimensions": self.dim,
                "snapshotCounts": self.snapshot_counts,
                "injectedFailures": ["backends.put", "graph_rag.index"],
                "cloudModelUntested": True, "holdoutUnused": True,
                "requests": self.traces,
                "stubs": ["identity gateway", "Redis quota", "fact and summary generation", "answer generation"],
                "accuracy": None, "passed": True}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--neo4j-lib", required=True, type=Path)
    ap.add_argument("--qdrant", required=True, type=Path)
    args = ap.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", GRAPH_DENSE_ENCODER="1",
                      HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
    print(json.dumps(VectorProbe().run_vectors(args.neo4j_lib, args.qdrant)))
