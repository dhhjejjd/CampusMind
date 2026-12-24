"""Exercise the streaming HTTP contract without contacting an external model."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
import json
from fastapi.testclient import TestClient
import app
import knowledge
import store


class UiKnowledgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = patch.object(store, "ROOT", Path(temp.name))
        root.start()
        self.addCleanup(root.stop)
        app.app.dependency_overrides[app.owner] = lambda uid: uid
        self.addCleanup(app.app.dependency_overrides.pop, app.owner)
        self.client = TestClient(app.app).__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_list_uses_owner_and_verifiable_filename(self):
        doc = str(uuid4())
        path = "/users/student/scopes/course/documents/" + doc
        self.assertEqual(self.client.put(path, params={"format":"md","name":"活动策划.md"}, content=b"# A").status_code, 202)
        rows = self.client.get("/users/student/documents").json()
        self.assertEqual([(r["name"],r["scope"],r["id"]) for r in rows], [("活动策划.md","course",doc)])
        self.assertEqual(self.client.get("/users/another/documents").json(), [])
        self.client.delete(path)
        self.assertEqual(self.client.get("/users/student/documents").json(), [])

    def test_workflow_route(self):
        reply={"answer":"工作流回答 [1]","sources":[{"ref":1}]}
        with patch.object(knowledge,"answer",return_value=reply) as answer:
            result=self.client.post("/users/student/scopes/course/ask/stream",
                json={"question":"问题","mode":"global","workflow":True})
            answer.assert_called_once_with("student","course","问题","global",True)
            self.assertEqual(json.loads(result.text.splitlines()[-1]),{"type":"done","data":reply})

    def frames(self, deltas, changed=False):
        context = {"manifest":{"doc":1}, "prompt":"question","sources":[{"ref":1,"chunk":"c1","owner":"student","scope":"course","document":"doc","version":1,"text":"资料"}],"context":{"sources":[{"text":"资料"}]}}
        with patch.object(knowledge,"retrieve",return_value=context), patch.object(knowledge.be,"generate_stream",return_value=iter(deltas)), patch.object(store,"ready",return_value={} if changed else context["manifest"]):
            with self.client.stream("POST","/users/student/scopes/course/ask/stream",json={"question":"问题","mode":"hybrid"}) as r:
                self.assertEqual(r.headers["x-accel-buffering"],"no")
                return [json.loads(line) for line in r.iter_lines()]

    def test_sources_correspond_to_real_deltas(self):
        events=self.frames(["资料", "[1]"])
        self.assertEqual([x["type"] for x in events],["status","status","done"])
        self.assertEqual(events[-1]["data"]["sources"][0]["chunk"],"c1")
        self.assertEqual(events[-1]["data"]["answer"],"资料[1]")

    def test_invalid_citation_or_changed_index_cannot_complete(self):
        self.assertEqual(self.frames(["无来源[8]"])[-1]["type"],"error")
        self.assertEqual(self.frames(["虚构内容 [1]"])[-1]["type"],"error")
        self.assertEqual([f["type"] for f in self.frames(["资料 [1]"],True)],["status","error"])

