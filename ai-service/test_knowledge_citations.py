"""Unit tests for heading-aware reranking and citation/abstention verification."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def _load_knowledge():
    try:
        import knowledge
        return knowledge
    except ModuleNotFoundError:
        saved = {name: sys.modules.get(name) for name in ("backends", "graph_rag", "store")}
        try:
            for name in ("backends", "graph_rag", "store"):
                if name not in sys.modules:
                    sys.modules[name] = types.ModuleType(name)
            spec = importlib.util.spec_from_file_location("_knowledge_standalone", HERE / "knowledge.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
        finally:
            for name, old in saved.items():
                if old is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = old


knowledge = _load_knowledge()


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
        sources = [
            {"ref": 1, "chunk": "c1", "heading": "", "text": "开放时间为 08:00-22:00"},
            {"ref": 2, "chunk": "c2", "heading": "", "text": "开放时间为 08:00-22:00"},
        ]
        out = knowledge.verify_answer("开放时间为 08:00-22:00 [2]。", sources)
        self.assertEqual(out["sources"], [sources[1]])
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
