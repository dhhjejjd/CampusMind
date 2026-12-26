"""Exercise the real answer verifier and NDJSON routes with synthetic model output."""
import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
import knowledge
import store


class RefusalContractTests(unittest.TestCase):
    def setUp(self):
        self.sources = [
            {"ref": 1, "text": "图书馆工作日开放，未提供证件时无法入场。", "chunk": "private-1"},
            {"ref": 2, "text": "示范专用保密片段", "chunk": "private-2"},
        ]
        self.ctx = {
            "manifest": {"doc": 4},
            "sources": self.sources,
            "context": {"sources": self.sources},
            "prompt": "synthetic",
        }
        self.path = "/users/reader/scopes/course/ask"
        self.query = {"question": "问题", "mode": "hybrid"}
        self.enterContext(patch.object(app, "PORTABLE", False))
        self.enterContext(patch.dict(app.app.dependency_overrides, {app.owner: lambda uid: uid}))
        self.enterContext(patch.object(store, "audit"))
        self.ready = self.enterContext(patch.object(store, "ready", return_value=self.ctx["manifest"]))
        self.enterContext(patch.object(knowledge, "retrieve", return_value=self.ctx))
        # No network requests or persistent database are needed for these endpoints.
        self.client = TestClient(app.app)
        self.addCleanup(self.client.close)

    def frames(self, deltas):
        with patch.object(knowledge.be, "generate_stream", return_value=iter(deltas)):
            result = self.client.post(self.path + "/stream", json=self.query)
        self.assertEqual(result.status_code, 200)
        return [json.loads(row) for row in result.text.splitlines()]

    def assert_refusal(self, result):
        self.assertTrue(result.get("abstained"))
        self.assertEqual(result["sources"], [])
        self.assertNotRegex(result["answer"], r"\[|private-|示范专用|保密片段")
        self.assertIn("无法", result["answer"])

    def test_cited_abstentions_never_echo_text_or_sources(self):
        for reply in (
            "无法回答 [1]。",
            "无 [1] 法 回 答。",
            "未提供相关详情 [2]。",
            "依据不足。 [1][2]",
            "根据资料 [1]，无法确认示范专用保密片段 [2]。",
            "资料未提供这个信息 [2]。",
            "抱歉，我不能提供该信息 [2]。",
            "Insufficient evidence [2].",
            "无法确认示范专用保密片段。",
        ):
            with self.subTest(reply=reply):
                self.assert_refusal(knowledge.verify_answer(reply, self.sources))

    def test_no_raw_deltas_for_refusals_including_split_and_trailing_refs(self):
        for deltas in (
            ["无法回答 [1]。"],
            ["无法回答。", " [", "1", "]"],
            ["根据资料 [1]", "，无法确认示范专用保密片段 [2]。"],
            ["[1]。", "依据不足。"],
            ["无法确认示范专用保密片段"],
        ):
            with self.subTest(deltas=deltas):
                events = self.frames(deltas)
                self.assertEqual([event["type"] for event in events], ["status", "done"])
                self.assert_refusal(events[-1]["data"])

    def test_workflow_and_generation_use_the_same_verifier(self):
        reply = "无法回答 [1][2]。"
        with patch.object(knowledge.be, "generate", return_value=reply) as generate, \
             patch.object(knowledge.be, "dify", return_value=reply) as dify:
            for workflow in (False, True):
                query = {**self.query, "workflow": workflow}
                result = self.client.post(self.path, json=query)
                self.assertEqual(result.status_code, 200)
                self.assert_refusal(result.json())
            result = self.client.post(self.path + "/stream", json=query)
            events = [json.loads(row) for row in result.text.splitlines()]
            self.assertEqual([event["type"] for event in events], ["status", "status", "done"])
            self.assert_refusal(events[-1]["data"])
            self.assertEqual(dify.call_count, 2)
            generate.assert_called_once()

    def test_invalid_ref_long_or_mixed_response_remains_invalid(self):
        for reply in (
            "无法回答 [9]。",
            "[1]。",
            "图书馆工作日开放 [1]。 [2]",
            "图书馆工作日开放 [1]。另一条未引用的内容。",
            "依据不足。" * 60 + " [1]",
            "资料未提及截止日期。图书馆工作日开放 [1]。",
            "图书馆工作日开放 [1]。无法回答 [2]。",
        ):
            with self.subTest(reply=reply):
                with self.assertRaisesRegex(ValueError, "citations"):
                    knowledge.verify_answer(reply, self.sources)
                events = self.frames([reply])
                self.assertEqual([event["type"] for event in events], ["status", "error"])
                self.assertTrue(events[-1]["retract"])

    def test_version_change_during_refusal_fails_closed(self):
        self.ready.side_effect = [self.ctx["manifest"], {"doc": 5}]
        events = self.frames(["依据不足 [1]。"])
        self.assertEqual([event["type"] for event in events], ["status", "error"])
        self.assertTrue(events[-1]["retract"])

    def test_negative_rule_is_not_a_refusal(self):
        self.sources[0]["text"] += "管理员不能删除别人的文档。"
        reply = "未提供证件时无法入场 [1]。管理员不能删除别人的文档 [1]。"
        events = self.frames([reply])
        self.assertEqual([event["type"] for event in events], ["status", "delta", "done"])
        self.assertEqual(events[-1]["data"], {"answer": reply, "sources": self.sources[:1]})

    def test_mixed_stream_retracts_after_verified_fact_without_releasing_refusal(self):
        fact = "图书馆工作日开放 [1]。"
        events = self.frames([fact, "无法回答 [2]。"])
        self.assertEqual([event["type"] for event in events], ["status", "delta", "error"])
        self.assertEqual(events[1]["data"], fact)
        self.assertTrue(events[-1]["retract"])
