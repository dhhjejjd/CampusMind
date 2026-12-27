"""Regression cases for citation coverage bypasses reported in review 366."""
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
            spec = importlib.util.spec_from_file_location("_knowledge_grounding366", HERE / "knowledge.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        finally:
            for name, old in saved.items():
                if old is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = old


knowledge = _load_knowledge()


class Grounding366Tests(unittest.TestCase):
    def setUp(self):
        self.sources = [
            {"ref": 1, "chunk": "c1", "heading": "开放时间", "text": "图书馆工作日开放。"},
            {
                "ref": 2,
                "chunk": "c2",
                "heading": "借阅规则",
                "text": "本科生最多借阅十五册图书，借期三十天，逾期每天扣减信用分一分。",
            },
        ]

    def test_short_fabricated_claims_cannot_bypass(self):
        for answer in ("假的 [1]。", "天气 [1]。", "不存在 [1]。"):
            with self.subTest(answer=answer), self.assertRaisesRegex(ValueError, "ungrounded citations"):
                knowledge.verify_answer(answer, self.sources)

    def test_mixed_supported_and_fabricated_long_claim_fails(self):
        for answer in (
            "图书馆工作日开放，星期三将延长至晚上十点 [1]。",
            "图书馆工作日开放，所有学生都能在周末通宵学习 [1]。",
        ):
            with self.subTest(answer=answer), self.assertRaisesRegex(ValueError, "ungrounded citations"):
                knowledge.verify_answer(answer, self.sources)

    def test_comma_does_not_extend_citation_to_later_claim(self):
        with self.assertRaisesRegex(ValueError, "citations"):
            knowledge.verify_answer("图书馆工作日开放 [1]，周末可通宵学习。", self.sources)

    def test_supported_claims_still_pass(self):
        out = knowledge.verify_answer("图书馆工作日开放 [1]。", self.sources)
        self.assertEqual([source["ref"] for source in out["sources"]], [1])
        out = knowledge.verify_answer("本科生最多借阅十五册图书，借期三十天 [2]。", self.sources)
        self.assertEqual([source["ref"] for source in out["sources"]], [2])


if __name__ == "__main__":
    unittest.main()
