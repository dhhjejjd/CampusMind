"""Pure-Python unit tests for heading-aware reranking and citation/abstention verification."""
import re
import types
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
for stub_name in ("backends", "graph_rag", "store"):
    if stub_name not in sys.modules:
        sys.modules[stub_name] = types.ModuleType(stub_name)

import knowledge  # noqa: E402


class KnowledgeCitationTests(unittest.TestCase):
    def test_rerank_passage_includes_heading(self):
        self.assertEqual(
            knowledge.rerank_passage({"heading": "报销流程", "text": "提交发票后三个工作日内审核"}),
            "报销流程\n提交发票后三个工作日内审核",
        )
        self.assertEqual(
            knowledge.rerank_passage({"heading": "", "text": "仅正文内容"}),
            "仅正文内容",
        )

    def test_valid_citation_returns_referenced_sources(self):
        sources = [{"ref": 1, "chunk": "c1"}, {"ref": 2, "chunk": "c2"}]
        out = knowledge.verify_answer("开放时间为 08:00-22:00 [2]。", sources)
        self.assertEqual(out["sources"], [{"ref": 2, "chunk": "c2"}])
        self.assertNotIn("abstained", out)

    def test_honest_abstention_allowed_without_citation(self):
        sources = [{"ref": 1, "chunk": "c1"}]
        out = knowledge.verify_answer("给定资料依据不足，无法确认具体截止时间。", sources)
        self.assertEqual(out["sources"], [])
        self.assertTrue(out["abstained"])

    def test_uncited_claim_and_invalid_ref_rejected(self):
        sources = [{"ref": 1, "chunk": "c1"}]
        with self.assertRaisesRegex(ValueError, "citations"):
            knowledge.verify_answer("图书馆全年 24 小时开放。", sources)
        with self.assertRaisesRegex(ValueError, "citations"):
            knowledge.verify_answer("根据资料 [7] 说明。", sources)


if __name__ == "__main__":
    unittest.main()
