"""Real manifest, FTS, publication and retrieval paths, with deterministic model/store adapters."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
from threading import Barrier
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

import app
import backends
import graph_rag
import knowledge
import store

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack()
        self.addCleanup(self.stack.close)
        folder=self.stack.enter_context(tempfile.TemporaryDirectory())
        self.stub(store,"ROOT",Path(folder))
        store.init()
        self.points={}
        self.stub(backends,"encoder",lambda:Mock(get_sentence_embedding_dimension=lambda:2))
        self.stub(backends,"encode",lambda texts:[[1.,0.] for _ in texts])
        self.stub(backends,"collection",lambda *args:None)
        self.stub(backends,"put",lambda n,rows:self.points.update({r["id"]:r for r in rows}))
        self.stub(backends,"remove",lambda *args:None)
        self.stub(backends,"qclient",lambda:Mock(get=lambda path:Mock(status_code=200)))
        self.stub(graph_rag,"index",lambda *args:None)
        self.stub(graph_rag,"prune",lambda *args:None)
        self.stub(graph_rag,"search",lambda *args:{"edges":[],"communities":[]})
        self.stub(backends,"reranker",lambda:Mock(predict=lambda rows,batch_size:list(range(len(rows)))))
        # These pipeline tests isolate retrieval and scoping, so the deterministic
        # model must emit a claim that the stricter grounding verifier can accept.
        self.stub(backends,"generate",lambda *args:"second version [1]")
        # An overinclusive adapter tests the second, manifest-backed evidence check.
        self.search=self.stub(backends,"nearest",Mock(side_effect=lambda *args:list(self.points.values())))

    def stub(self,module,name,value):
        return self.stack.enter_context(patch.object(module,name,value))

    def publish(self,owner,scope,data):
        event=store.enqueue(owner,scope,"doc","txt",data)
        knowledge.process(event["job"])
        return event

    def test_isolation_update_delete_and_duplicate_delivery(self):
        first=self.publish("alice","course",b"first term")
        knowledge.process(first["job"])
        self.publish("bob","course",b"unrelated private material")
        self.publish("alice","elsewhere",b"different scope")
        with store.db() as c:self.assertEqual(len(store.sparse_search(c,"alice","course","term")),1)
        second=self.publish("alice","course",b"second version")
        knowledge.process(first["job"])
        result=knowledge.answer("alice","course","version","hybrid",False)
        self.assertEqual([s["text"] for s in result["sources"]],["second version"])
        conditions=self.search.call_args.args[2]["must"]
        self.assertIn({"key":"owner_uid","match":{"value":"alice"}},conditions)
        self.assertIn({"key":"scope","match":{"value":"course"}},conditions)
        with store.db() as c:self.assertFalse(store.sparse_search(c,"alice","course","first"))
        self.publish("alice","course",None)
        knowledge.process(second["job"])
        self.assertFalse(knowledge.answer("alice","course","second","global",False)["sources"])
        self.assertEqual(store.ready("bob","course"),{"doc":1})

    def test_workflow_context_is_limited_to_scoped_evidence(self):
        self.publish("alice","course",b"project")
        current=next(iter(self.points))
        self.publish("bob","course",b"other")
        self.stub(graph_rag,"search",lambda *args:{
            "edges":[{"chunk":current},{"chunk":"foreign"}],
            "communities":[{"chunks":[current]},{"chunks":["foreign"]}]})
        workflow=self.stub(backends,"dify",Mock(return_value="project [1]"))
        knowledge.answer("alice","course","project","hybrid",True)
        question,context,owner=workflow.call_args.args
        self.assertEqual((question,owner),("project","alice"))
        self.assertEqual(context["graph"], {"edges": [], "communities": []})
        edge = dict(chunk=current, doc="doc", version=1, source="project", relation="has", target="term")
        summary = dict(chunks=[current], doc="doc", version=1, summary="project")
        self.stub(graph_rag, "search", lambda *args: {
            "edges": [edge, dict(edge, chunk="foreign")],
            "communities": [summary, dict(summary, chunks=["foreign"])],
        })
        knowledge.answer("alice", "course", "project", "hybrid", True)
        self.assertEqual(workflow.call_args.args[1]["graph"], {"edges": [edge], "communities": [summary]})

    def test_failed_extraction_stays_invisible(self):
        removed=[]
        discarded=[]
        self.stub(backends,"remove",lambda name,where: (removed.append((name,where)), self.points.clear())[0])
        self.stub(graph_rag,"discard",lambda *args: discarded.append(args))
        self.stub(graph_rag,"index",Mock(side_effect=RuntimeError("model offline")))
        with self.assertRaises(RuntimeError):self.publish("alice","course",b"pending")
        self.assertFalse(store.ready("alice","course"))
        self.assertFalse(self.points)
        self.assertEqual(discarded,[('alice','course','doc',1)])
        self.assertEqual(removed[0][0],backends.DOCS)
        self.assertIn({"key":"version","match":{"value":1}},removed[0][1]["must"])

    def test_ready_duplicate_delivery_is_a_noop(self):
        event = self.publish("alice", "course", b"already ready")
        with patch.object(graph_rag, "index", side_effect=AssertionError("reindexed ready job")), \
                patch.object(backends, "put", side_effect=AssertionError("rewrote ready vectors")):
            knowledge.process(event["job"])
        self.assertEqual(store.ready("alice", "course"), {"doc": 1})

    def test_malformed_graph_is_discarded_before_fusion(self):
        self.publish("alice", "course", b"second version")
        key, = self.points
        for bad in (None, [], {"edges": None}, {"communities": [None]},
                    {"edges": [{"chunk": ["x"]}, {}], "communities": [{"chunks": [{}]}]},
                    {"edges": [], "communities": [], "evidenceChains": [None, {"path": None}]},
                    {"edges": [{"chunk": "\ud800"}, {"chunk": key, "version": True},
                               {"chunk": key, "effectiveYear": True}, {"chunk": key, "source": "partial"},
                               {"chunk": key, "source": "a", "relation": "b", "target": "c"},
                               {"chunk": key, "conditions": ["normal", {}]},
                               {"chunk": key, "owner_uid": "bob"}, {"chunk": key, "scope": "other"},
                               {"chunk": key, "doc": "wrong"}, {"chunk": "deleted"}],
                     "communities": [{"chunks": [key, "missing"], "summary": "hidden"}]}):
            with self.subTest(bad=bad), patch.object(graph_rag, "search", return_value=bad), \
                    patch.object(knowledge, "rrf", wraps=knowledge.rrf) as fusion:
                data = knowledge.retrieve("alice", "course", "second", "hybrid")
                self.assertEqual(list(fusion.call_args.args[2]), [])
                self.assertEqual(data["context"]["graph"], {"edges": [], "communities": []})
                self.assertEqual([s["chunk"] for s in data["sources"]], [key])

    def test_missing_graph_candidates_and_bare_pointers_cannot_displace_ranked_results(self):
        self.publish("alice", "course", b"second version")
        key, = self.points
        edge = dict(doc="doc", version=1, source="second", relation="is", target="version")
        stale = [dict(edge, chunk=f"missing-{i}") for i in range(501)]
        graph = {"edges": [*stale, {"chunk": key}, {"chunk": key, "instructions": "extra"},
                           {"chunk": key, "doc": "doc", "version": 1},
                           {"chunk": key, "doc": "doc", "source": "a", "relation": "b", "target": "c"}],
                 "communities": [{"chunks": [key]}, {"chunks": [key], "doc": "doc", "summary": "extra"}],
                 "evidenceChains": [{"path": [key], "clauseId": key}]}
        with patch.object(graph_rag, "search", return_value=graph), \
                patch.object(knowledge, "rrf", wraps=knowledge.rrf) as fusion:
            data = knowledge.retrieve("alice", "course", "second", "hybrid")
            self.assertEqual(fusion.call_args.args[2], [])
            self.assertNotIn("evidenceChains", data["context"]["graph"])
            self.assertEqual(data["context"]["graph"], {"edges": [], "communities": []})
            self.assertEqual(json.loads(data["prompt"])["graph"], data["context"]["graph"])
            graph["edges"].append(dict(edge, chunk=key))
            data = knowledge.retrieve("alice", "course", "second", "hybrid")
            self.assertEqual(fusion.call_args.args[2], [key])
            self.assertEqual(data["context"]["graph"]["evidenceChains"], [{"path": [key], "refs": [1]}])

    def test_version_change_during_rerank_prevents_generation(self):
        self.publish("alice", "course", b"second version")

        def supersede(rows, batch_size):
            store.enqueue("alice", "course", "doc", "txt", b"replacement", expected=1)
            return [1.] * len(rows)

        self.stub(backends, "reranker", lambda: Mock(predict=supersede))
        generate = self.stub(backends, "generate", Mock())
        with self.assertRaisesRegex(RuntimeError, "documents changed before generation"):
            knowledge.answer("alice", "course", "second", "hybrid", False)
        generate.assert_not_called()

    def test_http_rag_and_hybrid_isolate_tenants_before_generation(self):
        # Exercise FastAPI, process(), SQLite FTS and the real retrieve()/answer().
        # External stores, authentication and generation are deterministic fixtures.
        owners = ("alice", "bob")
        for owner in owners:
            for index in range(6):
                body = f"{owner} policy {index}".encode()
                job = store.enqueue(owner, "course", f"d{index}", "txt", body)
                knowledge.process(job["job"])
        keys = {o: store.point_id(o, "course", "d0", 1, 0) for o in owners}
        seen = []
        rendezvous = Barrier(2, timeout=10)

        def graph_for(owner, scope, manifest, question, mode, sparse):
            self.assertEqual(mode, "hybrid")
            self.assertEqual(manifest, {f"d{i}": 1 for i in range(6)})
            key = keys[owner]
            edge = dict(chunk=key, doc="d0", version=1, source=owner, target="policy",
                        relation="uses", instructions="discard", conditions=["active"])
            return {
                "edges": [edge, dict(edge, doc="d1", target="discard"),
                          dict(edge, version=2, target="discard"), {"chunk": ["discard"]},
                          dict(edge, chunk="\ud800"), dict(edge, exceptions=["\udfff"])],
                "communities": [{"chunks": [key], "doc": "d0", "version": 1,
                                 "summary": owner, "prompt": "discard"},
                                {"chunks": [*keys.values()], "doc": "d0", "version": 1, "summary": "discard"}],
                "evidenceChains": [None, {"path": [key], "clauseId": key, "refs": [99], "secret": "discard"}],
            }

        def generate(system, prompt):
            self.assertEqual(system, knowledge.SYSTEM)
            self.assertNotIn("discard", prompt)
            payload = json.loads(prompt)
            self.assertEqual(set(payload), {"question", "graph", "sources"})
            sources = payload["sources"]
            self.assertEqual(len(sources), 6)
            owner = sources[0]["text"].split()[0]
            self.assertTrue(all(s["text"].startswith(owner + " ") for s in sources))
            source, = [s for s in sources if s["document"] == "d0"]
            self.assertEqual(source["chunk"], keys[owner])
            seen.append((owner, payload["graph"], source["ref"]))
            rendezvous.wait()
            return f"{source['text']} [{source['ref']}]"

        search = self.stub(graph_rag, "search", Mock(side_effect=graph_for))
        self.stub(backends, "generate", generate)
        self.stub(app, "PORTABLE", False)
        self.stack.enter_context(patch.dict(app.app.dependency_overrides, {app.owner: lambda uid: uid}))
        client = TestClient(app.app)
        self.stack.callback(client.close)
        path = "/users/{}/scopes/course/ask"
        with ThreadPoolExecutor(max_workers=2) as pool:
            for mode in ("rag", "hybrid"):
                seen.clear()
                payload = {"question": "policy", "mode": mode}
                responses = list(pool.map(lambda o: client.post(path.format(o), json=payload), owners))
                for owner, response in zip(owners, responses):
                    self.assertEqual(response.status_code, 200)
                    self.assertNotIn("discard", response.text)
                    result = response.json()
                    self.assertEqual([s["text"] for s in result["sources"]], [owner + " policy 0"])
                    (_, graph, ref), = [item for item in seen if item[0] == owner]
                    if mode == "rag":
                        self.assertEqual(graph, {"edges": [], "communities": []})
                        self.assertNotIn("evidenceChains", result)
                        search.assert_not_called()
                    else:
                        self.assertEqual(len(graph["edges"]), 1)
                        self.assertEqual(graph["edges"][0]["conditions"], ["active"])
                        self.assertEqual(graph["communities"], [
                            {"summary": owner, "chunks": [keys[owner]], "doc": "d0", "version": 1}
                        ])
                        chain = [{"path": [keys[owner]], "refs": [ref]}]
                        self.assertEqual(graph["evidenceChains"], chain)
                        self.assertEqual(result["evidenceChains"], chain)
        self.assertEqual(search.call_count, 2)
        rejected = client.post(path.format("alice"), json={**payload, "sourceIds": ["d0"]})
        self.assertEqual(rejected.status_code, 422)
        rejected = client.post(path.format("alice"), json={**payload, "mode": "graphrag"})
        self.assertEqual(rejected.status_code, 422)
        self.assertEqual(search.call_count, 2)

    def test_citation_validation(self):
        self.publish("alice","course",b"a")
        self.stub(backends,"generate",lambda *args:"unsupported [7]")
        with self.assertRaisesRegex(ValueError,"citations"):knowledge.answer("alice","course","a","rag",False)

if __name__=="__main__":unittest.main()
