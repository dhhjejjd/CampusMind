import copy
import json
import pathlib
import tempfile
import unittest

from run_persona_sim import metrics
from verify_receipt import verify

HERE = pathlib.Path(__file__).resolve().parent


class PersonaSimulationTest(unittest.TestCase):
    def test_fifty_unique_personas_cover_required_scenarios(self):
        rows = json.loads((HERE / "profiles50.json").read_text("utf8"))
        self.assertEqual(50, len(rows))
        self.assertEqual(50, len({row["id"] for row in rows}))
        self.assertEqual({"leave", "space", "eligibility"}, {row["kind"] for row in rows})
        text = json.dumps(rows, ensure_ascii=False)
        for phrase in ("新生", "毕业班", "转专业", "病假", "缓考", "资助", "前10%", "前30%", "缺口"):
            self.assertIn(phrase, text)
        for row in rows:
            self.assertTrue(row["expectedTools"])
            self.assertTrue(row["category"])

    def test_metrics_are_recomputable_and_reject_hidden_failures(self):
        rows = [
            {"completed": True, "toolParameterAccurate": True, "expectedClauseHits": 2, "expectedClauseTotal": 2,
             "steps": [{"ms": 10}, {"ms": 20}], "invalidAttempts": [{"blocked": True}, {"blocked": True}]},
            {"completed": False, "toolParameterAccurate": True, "expectedClauseHits": 1, "expectedClauseTotal": 2,
             "steps": [{"ms": 30}], "invalidAttempts": [{"blocked": False}]},
        ]
        result = metrics(rows)
        self.assertEqual(0.5, result["taskCompletionRate"])
        self.assertEqual(1.0, result["toolParameterAccuracy"])
        self.assertEqual(0.666667, result["illegalOperationInterceptionRate"])
        self.assertEqual(0.75, result["conflictClauseDetectionRate"])
        self.assertEqual(20, result["meanHttpLatencyMs"])
        self.assertEqual(30, result["p95HttpLatencyMs"])

    def test_receipt_verifier_detects_tampering_and_credentials(self):
        original = json.loads((HERE / "receipt.json").read_text("utf8"))
        with tempfile.TemporaryDirectory() as directory:
            target = pathlib.Path(directory) / "receipt.json"
            changed = copy.deepcopy(original)
            changed["metrics"]["taskCompletionRate"] = 0.98
            target.write_text(json.dumps(changed), encoding="utf8")
            with self.assertRaises(ValueError):
                verify(target)
            changed = copy.deepcopy(original)
            changed["rows"][0]["password"] = "must-never-be-stored"
            target.write_text(json.dumps(changed), encoding="utf8")
            with self.assertRaises(ValueError):
                verify(target)

    def test_concurrency_evidence_requires_one_success_and_one_conflict(self):
        evidence = json.loads((HERE / "concurrency_evidence385.json").read_text("utf8"))
        self.assertEqual(evidence["evaluationType"], "agent-confirm-concurrency-evidence")
        self.assertEqual(evidence["checks"]["concurrentProfiles"], 50)
        self.assertEqual(evidence["checks"]["eachProfileStatusSet"], "{200,409}")
        self.assertEqual(evidence["checks"]["staleRevisionRejected"], 50)
        self.assertTrue(evidence["checks"]["eachProfileBlocked"])
        self.assertTrue(evidence["checks"]["uniqueTodoReadback"])
        self.assertTrue(evidence["checks"]["withdrawalReadback"])
        self.assertRegex(evidence["sourceReceiptSha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
