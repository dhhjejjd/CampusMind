"""Regression and security hardening tests for CampusMind AI Service (batch 344)."""
import json
import os
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import app
import backends
import graph_rag
import knowledge
import store


class Hardening344Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root_patch = patch.object(store, "ROOT", Path(self.tmp.name))
        root_patch.start()
        self.addCleanup(root_patch.stop)
        store.init()

    def test_neutral_service_title(self):
        self.assertEqual(app.app.title, "CampusMind AI Service")

    def test_real_redis_pool_is_shared_only_inside_one_lifespan(self):
        import asyncio
        from types import SimpleNamespace

        async def exercise():
            instance = SimpleNamespace(state=SimpleNamespace())
            request = SimpleNamespace(app=instance)
            async with app.lifespan(instance):
                clients = await asyncio.gather(*(app.get_redis(request) for _ in range(32)))
                self.assertTrue(all(c.connection_pool is clients[0].connection_pool for c in clients))
            self.assertIsNone(instance.state.redis_client)
            async with app.lifespan(instance):
                fresh = await app.get_redis(request)
                self.assertIsNot(fresh.connection_pool, clients[0].connection_pool)

        with patch.object(app, "PORTABLE", False), patch.dict(os.environ, {"CAMPUS_REDIS": "redis://localhost:6379"}):
            asyncio.run(exercise())

    def test_shared_redis_pool_reused_and_closed(self):
        created = []

        class FakeRedis:
            def __init__(self, url, socket_timeout=3):
                self.url = url
                self.eval_calls = 0
                self.getdel_calls = 0
                self.closed = 0
                created.append(self)

            async def eval(self, script, numkeys, key):
                self.eval_calls += 1
                return 1

            async def getdel(self, key):
                self.getdel_calls += 1
                return b"alice"

            async def aclose(self):
                self.closed += 1

        class IdentityOk:
            def __init__(self, **kw):
                pass

            async def get(self, url, headers):
                return httpx.Response(200, json={"user": "alice"}, request=httpx.Request("GET", url))

            async def aclose(self):
                pass

        fake_redis_mod = type("FakeRedisModule", (), {"Redis": type("Redis", (), {"from_url": staticmethod(FakeRedis)})})
        with patch.object(app, "PORTABLE", False), \
             patch.dict(os.environ, {"CAMPUS_REDIS": "redis://test-pool:6379", "INTERNAL_API_TOKEN": "fixture"}), \
             patch.object(app.httpx, "AsyncClient", IdentityOk), \
             patch.dict(sys.modules, {"redis.asyncio": fake_redis_mod}):
            with TestClient(app.app) as client:
                headers = {"Authorization": "Bearer valid-token"}
                doc_id = str(uuid4())
                r1 = client.put(f"/users/alice/scopes/course/documents/{doc_id}?format=md", headers=headers, content=b"# a")
                r2 = client.put(f"/users/alice/scopes/course/documents/{doc_id}?format=md", headers=headers, content=b"# b")
                self.assertEqual(r1.status_code, 202)
                self.assertEqual(r2.status_code, 202)
                with patch("face.verify", return_value={"matched": True}):
                    fc = client.post(
                        "/internal/face-check",
                        headers={
                            "Authorization": "Bearer " + "A" * 43,
                            "X-Internal-Token": "fixture",
                        },
                        content=b"synthetic-image",
                    )
                self.assertEqual(fc.status_code, 200)
                self.assertEqual(len(created), 1)
                self.assertEqual(created[0].eval_calls, 2)
                self.assertEqual(created[0].getdel_calls, 1)
                self.assertEqual(created[0].closed, 0)
            self.assertEqual(created[0].closed, 1)

    def test_identity_failover_and_no_retry_on_401(self):
        seen = []

        class FailoverClient:
            def __init__(self, **kw):
                pass

            async def get(self, url, headers):
                seen.append(url)
                if "gateway" in url:
                    raise httpx.ConnectError("down", request=httpx.Request("GET", url))
                if "web1" in url:
                    return httpx.Response(503, request=httpx.Request("GET", url))
                return httpx.Response(200, json={"user": "alice"}, request=httpx.Request("GET", url))

            async def aclose(self):
                pass

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("IDENTITY_URL", None)
            os.environ.pop("IDENTITY_URLS", None)
            self.assertEqual(
                app.identity_urls(),
                [
                    "http://gateway/api/auth/me",
                    "http://web1:8080/api/auth/me",
                    "http://web2:8080/api/auth/me",
                ],
            )
            with patch.object(app.httpx, "AsyncClient", FailoverClient):
                with TestClient(app.app) as client:
                    # This test exercises identity failover, not face storage.
                    # The face status endpoint touches /vault, which is not writable
                    # by the non-root user used by some CI runners.
                    res = client.get("/users/alice/documents", headers={"Authorization": "Bearer tok"})
            self.assertEqual(res.status_code, 200)
            self.assertEqual(
                seen,
                [
                    "http://gateway/api/auth/me",
                    "http://web1:8080/api/auth/me",
                    "http://web2:8080/api/auth/me",
                ],
            )

        seen_401 = []

        class UnauthorizedClient:
            def __init__(self, **kw):
                pass

            async def get(self, url, headers):
                seen_401.append(url)
                return httpx.Response(401, request=httpx.Request("GET", url))

            async def aclose(self):
                pass

        with patch.dict(os.environ, {"IDENTITY_URLS": "http://n1:8080/api/auth/me,http://n2:8080/api/auth/me"}), \
             patch.object(app.httpx, "AsyncClient", UnauthorizedClient):
            with TestClient(app.app) as client:
                res = client.get("/users/alice/documents", headers={"Authorization": "Bearer tok"})
        self.assertEqual(res.status_code, 401)
        self.assertEqual(seen_401, ["http://n1:8080/api/auth/me"])

    def test_internal_guard_on_metrics_and_face_ready(self):
        with patch("face.configured", return_value=True):
            # Token-protected mode
            with patch.dict(os.environ, {"INTERNAL_API_TOKEN": "top-secret-token"}):
                with TestClient(app.app) as client:
                    self.assertEqual(client.get("/metrics").status_code, 401)
                    self.assertEqual(client.get("/internal/face-ready").status_code, 401)
                    self.assertEqual(
                        client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code,
                        403,
                    )
                    self.assertEqual(
                        client.get("/metrics", headers={"Authorization": "Bearer top-secret-token"}).status_code,
                        200,
                    )
                    self.assertEqual(
                        client.get("/internal/face-ready", headers={"X-Internal-Token": "top-secret-token"}).status_code,
                        200,
                    )

            # Missing token fails closed. Private Docker/LAN addresses are not
            # trusted because every tenant would otherwise share the same bucket.
            env_clean = {k: v for k, v in os.environ.items() if k not in ("INTERNAL_API_TOKEN", "METRICS_TOKEN", "INTERNAL_API_ALLOW_LOOPBACK")}
            with patch.dict(os.environ, env_clean, clear=True):
                with TestClient(app.app) as client:
                    self.assertEqual(client.get("/metrics").status_code, 503)
                    self.assertEqual(client.get("/internal/face-ready").status_code, 503)
                with TestClient(app.app, client=("8.8.8.8", 12345)) as ext_client:
                    self.assertEqual(ext_client.get("/metrics").status_code, 503)
                    self.assertEqual(ext_client.get("/internal/face-ready").status_code, 503)
                with TestClient(app.app, client=("172.18.0.5", 12345)) as priv_client:
                    self.assertEqual(priv_client.get("/metrics").status_code, 503)
                    self.assertEqual(priv_client.get("/internal/face-ready").status_code, 503)

            # Explicit loopback-only development override never trusts a LAN address.
            with patch.dict(os.environ, {**env_clean, "INTERNAL_API_ALLOW_LOOPBACK": "1"}, clear=True):
                with TestClient(app.app) as client:
                    self.assertEqual(client.get("/metrics").status_code, 200)
                    self.assertEqual(client.get("/internal/face-ready").status_code, 200)
                with TestClient(app.app, client=("172.18.0.5", 12345)) as priv_client:
                    self.assertEqual(priv_client.get("/metrics").status_code, 503)
                    self.assertEqual(priv_client.get("/internal/face-ready").status_code, 503)

    def test_distributed_trash_and_restore_and_process(self):
        doc_id = str(uuid4())
        event = store.enqueue("alice", "course", doc_id, "txt", b"campus schedule guide")
        table = store.lexical_table("alice", "course")
        with store.db() as c:
            c.execute("UPDATE doc SET state='ready' WHERE id=?", (doc_id,))
            c.execute("INSERT INTO chunk VALUES(?,?,?,?,?,?,?,?)", ("alice", "course", doc_id, 1, "c1", "campus schedule guide", "第1段", "日程"))
            c.execute(f"INSERT INTO {table}(id,doc,terms) VALUES(?,?,?)", ("c1", doc_id, "campus schedule guide"))

        app.app.dependency_overrides[app.owner] = lambda uid: uid
        try:
            with patch.object(app, "PORTABLE", False):
                with TestClient(app.app) as client:
                    # Cannot restore a non-trashed document
                    bad_restore = client.post(
                        f"/users/alice/scopes/course/documents/{doc_id}/edit",
                        json={"action": "restore", "version": 1},
                    )
                    self.assertEqual(bad_restore.status_code, 409)

                    # Trash succeeds in distributed mode
                    trashed = client.post(
                        f"/users/alice/scopes/course/documents/{doc_id}/edit",
                        json={"action": "trash", "version": 1},
                    )
                    self.assertEqual(trashed.status_code, 200)
                    trash_job = trashed.json()["job"]
                    with store.db() as c:
                        row = c.execute("SELECT state, version FROM doc WHERE id=?", (doc_id,)).fetchone()
                        self.assertEqual((row["state"], row["version"]), ("trash", 2))
                        self.assertEqual(c.execute("SELECT count(*) FROM chunk WHERE doc=?", (doc_id,)).fetchone()[0], 0)
                        self.assertEqual(c.execute(f"SELECT count(*) FROM {table} WHERE doc=?", (doc_id,)).fetchone()[0], 0)
                        job_row = c.execute("SELECT version, sent FROM job WHERE id=?", (trash_job,)).fetchone()
                        self.assertEqual((job_row["version"], job_row["sent"]), (2, 0))

                    # knowledge.process skips embedding/indexing, prunes Qdrant & Neo4j, keeps trash state, audits index_trash
                    encode_mock = Mock(side_effect=AssertionError("should not encode trashed doc"))
                    graph_index_mock = Mock(side_effect=AssertionError("should not graph-index trashed doc"))
                    remove_mock = Mock()
                    prune_mock = Mock()
                    with patch.object(backends, "encode", encode_mock), \
                         patch.object(graph_rag, "index", graph_index_mock), \
                         patch.object(backends, "qclient", return_value=Mock(get=lambda path: Mock(status_code=200))), \
                         patch.object(backends, "remove", remove_mock), \
                         patch.object(graph_rag, "prune", prune_mock):
                        knowledge.process(trash_job)
                    remove_mock.assert_called_once()
                    prune_mock.assert_called_once_with("alice", "course", doc_id, 2)
                    with store.db() as c:
                        row = c.execute("SELECT state, version FROM doc WHERE id=?", (doc_id,)).fetchone()
                        self.assertEqual((row["state"], row["version"]), ("trash", 2))
                        audit_row = c.execute(
                            "SELECT operation, outcome FROM audit WHERE request_id=?", (trash_job,)
                        ).fetchone()
                        self.assertEqual((audit_row["operation"], audit_row["outcome"]), ("index_trash", "ok"))

                    # Restore bumps version to 3, sets pending, creates new job
                    restored = client.post(
                        f"/users/alice/scopes/course/documents/{doc_id}/edit",
                        json={"action": "restore", "version": 2},
                    )
                    self.assertEqual(restored.status_code, 200)
                    restore_job = restored.json()["job"]
                    with store.db() as c:
                        row = c.execute("SELECT state, version FROM doc WHERE id=?", (doc_id,)).fetchone()
                        self.assertEqual((row["state"], row["version"]), ("pending", 3))
                        job_row = c.execute("SELECT version, sent FROM job WHERE id=?", (restore_job,)).fetchone()
                        self.assertEqual((job_row["version"], job_row["sent"]), (3, 0))
        finally:
            app.app.dependency_overrides.pop(app.owner, None)

        self.assertIsNotNone(event["job"])

    def test_sqlite_pragmas_and_audit_micro_batching(self):
        with store.db() as c:
            self.assertEqual(str(c.execute("PRAGMA journal_mode").fetchone()[0]).lower(), "wal")
            self.assertEqual(c.execute("PRAGMA synchronous").fetchone()[0], 1)  # NORMAL = 1
            self.assertEqual(c.execute("PRAGMA busy_timeout").fetchone()[0], 15000)

        before_tx = store._AUDIT_BATCHER.transactions
        before_rows = store._AUDIT_BATCHER.rows_written
        count = 24
        barrier = threading.Barrier(count)

        def write_one(i):
            barrier.wait(timeout=5)
            store.audit(f"user-{i}", "batch_op", "ok", f"target-{i}", f"req-{i}")
            # Read-after-write consistency immediately after audit() returns
            with store.db() as c:
                found = c.execute("SELECT count(*) FROM audit WHERE request_id=?", (f"req-{i}",)).fetchone()[0]
            return found

        with ThreadPoolExecutor(max_workers=count) as pool:
            results = list(pool.map(write_one, range(count)))
        self.assertEqual(results, [1] * count)
        with store.db() as c:
            total = c.execute("SELECT count(*) FROM audit WHERE operation='batch_op'").fetchone()[0]
        self.assertEqual(total, count)
        tx_used = store._AUDIT_BATCHER.transactions - before_tx
        rows_written = store._AUDIT_BATCHER.rows_written - before_rows
        self.assertEqual(rows_written, count)
        self.assertLess(tx_used, count)

    def test_verify_answer_abstain_loophole_and_grounding(self):
        sources = [
            {
                "ref": 1,
                "chunk": "c1",
                "heading": "图书馆借阅规则",
                "text": "本科生最多借阅十五册图书，借期三十天，逾期每天扣减信用分一分。",
            }
        ]
        # Long uncited abstention (> 240 chars) must fail
        long_abstain = "当前资料不足。" + ("校内实验室配备高速量子计算集群并提供全年无休免费住宿补贴。" * 10)
        with self.assertRaisesRegex(ValueError, "citations"):
            knowledge.verify_answer(long_abstain, sources)

        # Multi-sentence mixed abstention + uncited factual claim must fail
        with self.assertRaisesRegex(ValueError, "citations"):
            knowledge.verify_answer("给定资料未提及截止日期。但图书馆全年24小时免费开放并赠送笔记本电脑。", sources)

        # Short honest abstention passes
        ok_abstain = knowledge.verify_answer("给定资料依据不足，无法确认具体截止时间。", sources)
        self.assertTrue(ok_abstain["abstained"])

        # Completely unrelated fabricated claim slapping [1] must raise ungrounded citations
        with self.assertRaisesRegex(ValueError, "ungrounded citations"):
            knowledge.verify_answer("火星基地火箭发射窗口定于每周三凌晨并采用液态甲烷推进剂 [1]。", sources)

        # Grounded claim citing [1] passes
        grounded = knowledge.verify_answer("本科生最多借阅十五册图书，借期三十天 [1]。", sources)
        self.assertEqual(grounded["sources"][0]["ref"], 1)

        # Second fabricated sentence (>= 8 terms) in multi-sentence answer fails per-sentence grounding
        with self.assertRaisesRegex(ValueError, "ungrounded citations"):
            knowledge.verify_answer(
                "本科生最多借阅十五册图书 [1]。火星基地火箭发射窗口定于每周三凌晨并采用液态甲烷推进剂 [1]。",
                sources,
            )

    def test_stream_blocks_out_of_range_and_split_citations_early(self):
        context = {
            "manifest": {"doc": 1},
            "prompt": "question",
            "sources": [{"ref": 1, "chunk": "c1", "heading": "开放时间", "text": "体育馆工作日开放时间为八点到二十二点，周末需要提前预约场地。"}],
        }
        app.app.dependency_overrides[app.owner] = lambda uid: uid
        self.addCleanup(app.app.dependency_overrides.pop, app.owner)

        def run_stream(deltas):
            with patch.object(app, "PORTABLE", False), \
                 patch.object(knowledge, "retrieve", return_value=context), \
                 patch.object(knowledge.be, "generate_stream", return_value=iter(deltas)), \
                 patch.object(store, "ready", return_value=context["manifest"]):
                with TestClient(app.app) as client:
                    with client.stream("POST", "/users/alice/scopes/course/ask/stream", json={"question": "q"}) as r:
                        return [json.loads(line) for line in r.iter_lines()]

        # Split out-of-range citation [9] must never leak as delta
        split_events = run_stream(["有效前缀", "[", "9", "]", "后续内容。"])
        self.assertEqual(split_events[-1]["type"], "error")
        self.assertTrue(split_events[-1].get("retract"))
        self.assertEqual([e["type"] for e in split_events], ["status", "error"])

        # Clause with [9] emits zero leaked [9]
        mid_events = run_stream(["体育馆工作日开放 [9]。", "下一句"])
        self.assertEqual(mid_events[-1]["type"], "error")
        self.assertEqual([e["type"] for e in mid_events], ["status", "error"])

        # Sneaking 1 accidental matching word ("体育") into a fabricated claim must still fail >=20% grounding
        with self.assertRaisesRegex(ValueError, "ungrounded citations"):
            knowledge.verify_answer(
                "虽然提到体育，但火星基地火箭发射窗口定于每周三凌晨并采用液态甲烷推进剂 [1]。",
                context["sources"],
            )

        # Valid citation passes and streams incrementally BEFORE later chunks finish
        emitted_before_second_sentence = []
        timeline = []

        def incremental_gen(sys_prompt, user_prompt):
            yield "体育馆工作日开放时间为八点到二十二点"
            yield " [1]。"
            emitted_before_second_sentence.append("checkpoint")
            yield "周末需要提前预约场地 [1]。"

        with patch.object(app, "PORTABLE", False), \
             patch.object(knowledge, "retrieve", return_value=context), \
             patch.object(knowledge.be, "generate_stream", side_effect=incremental_gen), \
             patch.object(store, "ready", return_value=context["manifest"]):
            resp = app.stream_answer(app.Question(question="q"), None, uid="alice", scope="course")
            frames_out = []
            async def consume():
                async for raw in resp.body_iterator:
                    line = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
                    for part in line.splitlines():
                        if not part.strip():
                            continue
                        evt = json.loads(part)
                        frames_out.append(evt)
                        timeline.append((evt["type"], len(emitted_before_second_sentence)))
            import asyncio
            asyncio.run(consume())
        # First two delta chunks MUST emit before generator hits checkpoint for sentence 2!
        first_deltas = [chk for kind, chk in timeline if kind == "delta"]
        self.assertEqual(first_deltas, [0, 0, 1], "first verified clause must stream incrementally before second sentence generates")
        self.assertEqual(frames_out[-1]["type"], "done")

    def test_graph_rag_normalize_parse_and_bigram_idf_ranking(self):
        self.assertEqual(graph_rag.normalize_entity("  “ＥＣＤＳＡ  设备”  "), "ECDSA 设备")
        self.assertEqual(graph_rag.normalize_entity("《体育馆（东区）》"), "体育馆(东区)")
        self.assertEqual(graph_rag.normalize_entity("「图书馆」"), "图书馆")
        self.assertEqual(graph_rag.entity_key("  [ECDSA] "), graph_rag.entity_key("“ecdsa”"))

        noisy = 'Here are [2] extracted facts:\n```json\n[["体育馆", "举办", "羽毛球赛",], ["图书馆", "开放时间", "22:00",],]\n```\nDone.'
        triples = graph_rag.parse_triples(noisy)
        self.assertEqual(triples, [["体育馆", "举办", "羽毛球赛"], ["图书馆", "开放时间", "22:00"]])

        no_fence = 'Result: [["教学楼", "位于", "西区",],] trailing text'
        self.assertEqual(graph_rag.parse_triples(no_fence), [["教学楼", "位于", "西区"]])

        with self.assertRaises(ValueError):
            graph_rag.parse_triples("no json array here")

        # Multi-character Chinese bigram disambiguation
        edges = [
            {"source": "北楼学堂", "relation": "邻近", "target": "东侧广场", "chunk": "c1", "doc": "d1"},
            {"source": "东区教学楼", "relation": "配备", "target": "实验室设备", "chunk": "c2", "doc": "d1"},
            {"source": "图书馆总馆", "relation": "提供", "target": "自习座位", "chunk": "c3", "doc": "d1"},
        ]
        ranked = graph_rag.rank_edges(edges, "教学楼实验室")
        self.assertEqual(ranked[0]["chunk"], "c2")

        groups = [
            {"summary": "校园东侧教学楼与常规自习说明", "chunks": ["c1"], "doc": "d1"},
            {"summary": "校园西侧实验与常规器材说明", "chunks": ["c2"], "doc": "d2"},
            {"summary": "校园电工实训与安全准入核验流程说明", "chunks": ["c3"], "doc": "d3"},
        ]
        comm = graph_rag.rank_communities(groups, "电工实训安全准入", limit=2)
        self.assertEqual(comm[0]["doc"], "d3")


if __name__ == "__main__":
    unittest.main()
