import ast, json, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parent

class ZeroTuningTest(unittest.TestCase):
    def test_retrieval_has_no_oracle_filter(self):
        tree=ast.parse((ROOT/"run_deepseek_zero_tuning.py").read_text(encoding="utf8"))
        source=ast.unparse(tree)
        self.assertNotIn('item["sourceIds"]', source)
        self.assertIn("graph_rag.rank_edges", source)
        self.assertIn("\\\\w", source)
    def test_receipt_declares_scope(self):
        data=json.loads((ROOT/"receipt.json").read_text(encoding="utf8"))
        self.assertEqual(data["service"]["retrievalPolicy"],"all six frozen documents; no question sourceIds used")
        self.assertEqual(len(data["rows"]),80)
        self.assertNotIn("zhixing-campus", json.dumps(data,ensure_ascii=False))

if __name__=="__main__": unittest.main()
