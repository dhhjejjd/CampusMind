"""Real manifest, FTS, publication and retrieval paths, with deterministic model/store adapters."""
from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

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
        self.assertEqual(context["graph"],{"edges":[{"chunk":current}],"communities":[{"chunks":[current]}]})

    def test_failed_extraction_stays_invisible(self):
        self.stub(graph_rag,"index",Mock(side_effect=RuntimeError("model offline")))
        with self.assertRaises(RuntimeError):self.publish("alice","course",b"pending")
        self.assertFalse(store.ready("alice","course"))

    def test_citation_validation(self):
        self.publish("alice","course",b"a")
        self.stub(backends,"generate",lambda *args:"unsupported [7]")
        with self.assertRaisesRegex(ValueError,"citations"):knowledge.answer("alice","course","a","rag",False)

if __name__=="__main__":unittest.main()
