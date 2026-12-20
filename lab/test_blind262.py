import json, tempfile, unittest
from lab.blind262 import CORPUS, Output, evaluate, report, rule

class Blind262Test(unittest.TestCase):
    def test_frozen_corpus_and_rule_baseline(self):
        self.assertEqual(len(CORPUS), 8)
        result=evaluate(CORPUS, rule)
        self.assertEqual(result.total,8)
        self.assertGreaterEqual(result.accuracy,.75)
        self.assertEqual(result.unsafe,0)

    def test_invalid_model_output_is_guarded(self):
        outputs={c.case_id:Output("unsafe",.99,3,True) for c in CORPUS}
        raw=report(outputs)
        self.assertLessEqual(raw["model_raw"]["accuracy"],.5)
        guarded=raw["model_guarded"]
        self.assertGreater(guarded["abstentions"],0)
        self.assertEqual(guarded["unsafe"],0)

    def test_missing_model_response_abstains(self):
        result=report({"hold-01":Output("hold",.8,10,True)})
        self.assertEqual(result["model_raw"]["model_calls"],8)
        self.assertGreaterEqual(result["model_guarded"]["abstentions"],7)

if __name__ == "__main__": unittest.main()
