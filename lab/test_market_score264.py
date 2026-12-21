import unittest

from lab.market_score264 import score


def complete_metrics(**ai):
    metrics = {
        section: {"score": 80, "evidence": [f"{section}-report"]}
        for section in (
            "innovation", "application_value", "ai_quality", "experience",
            "performance", "engineering", "commercial_readiness",
        )
    }
    metrics["safety"] = {
        "unsafe_outputs": 0,
        "authorization_bypasses": 0,
        "duplicate_side_effects": 0,
        "credential_leaks": 0,
    }
    metrics["ai_quality"].update({
        "holdout_cases": 200,
        "net_gain": 12,
        "unsafe_outputs": 0,
        "severe_error_delta": 0,
        "p95_ratio": 1.4,
    })
    metrics["ai_quality"].update(ai)
    return metrics


class MarketScoreTest(unittest.TestCase):
    def test_missing_evidence_cannot_pass(self):
        result = score({})
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["score"], 0.0)

    def test_critical_safety_failure_zeroes_score(self):
        metrics = complete_metrics()
        metrics["safety"]["authorization_bypasses"] = 1
        result = score(metrics)
        self.assertEqual(result["score"], 0.0)
        self.assertIn("authorization_bypasses", result["critical_failures"])

    def test_ai_claim_requires_holdout_and_no_severe_regression(self):
        result = score(complete_metrics(severe_error_delta=0.1))
        self.assertFalse(result["ai_superiority"]["claim_allowed"])
        self.assertEqual(result["status"], "fail")

    def test_complete_evidence_can_pass(self):
        result = score(complete_metrics())
        self.assertTrue(result["ai_superiority"]["claim_allowed"])
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["score"], 80.0)


if __name__ == "__main__":
    unittest.main()
