import ast, json, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parent

class ZeroTuningTest(unittest.TestCase):
    def test_legacy_runner_is_not_replayed(self):
        source=(ROOT/"run_deepseek_zero_tuning.py").read_text(encoding="utf8")
        self.assertNotIn('item["sourceIds"]', source)
        self.assertIn("Historical receipt only", source)
        self.assertIn("competition/daily-ai/archive/natural-v1/run_holdout.py", source)

    def test_current_runner_uses_production_graph_path(self):
        current=(ROOT.parent/"archive"/"natural-v1"/"run_holdout.py").read_text(encoding="utf8")
        tree=ast.parse(current)
        source=ast.unparse(tree)
        self.assertNotIn('item["sourceIds"]', source)
        self.assertIn("graph_rag.parse_triples", current)
        self.assertIn("graph_rag.rank_edges", current)
    def test_receipt_declares_scope(self):
        data=json.loads((ROOT/"receipt.json").read_text(encoding="utf8"))
        self.assertEqual(data["service"]["retrievalPolicy"],"all six frozen documents; no question sourceIds used")
        self.assertEqual(len(data["rows"]),80)
        self.assertNotIn("zhixing-campus", json.dumps(data,ensure_ascii=False))

if __name__=="__main__": unittest.main()
