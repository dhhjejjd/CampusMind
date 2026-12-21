import unittest

from lab.explanation_burden261 import summarize, validate


class ExplanationBurdenTests(unittest.TestCase):
    def rows(self):
        return [
            {"case_id": "case-a01", "group": "baseline", "consent": True, "review_seconds": 60,
             "followups": 2, "decision": "adopt", "student_completed": True, "withdrawn": False},
            {"case_id": "case-a02", "group": "card", "consent": True, "review_seconds": 30,
             "followups": 1, "decision": "edit", "student_completed": True, "withdrawn": False},
            {"case_id": "case-a03", "group": "campus", "consent": True, "review_seconds": 90,
             "followups": 3, "decision": "reject", "student_completed": False, "withdrawn": False},
        ]

    def test_summary_is_descriptive_and_keeps_denominators(self):
        report = summarize(self.rows())
        self.assertEqual(report["status"], "insufficient_sample")
        self.assertEqual(report["groups"]["card"]["edited"], 1)
        self.assertEqual(report["groups"]["campus"]["student_completed"], 0)
        self.assertIn("proxy", report["interpretation"])

    def test_withdrawn_case_cannot_contribute_outcomes(self):
        row = self.rows()[0]
        row["withdrawn"] = True
        row["decision"] = None
        row["student_completed"] = False
        self.assertEqual(summarize([row])["groups"]["baseline"]["withdrawn"], 1)
        bad = self.rows()[0]
        bad["withdrawn"] = True
        with self.assertRaises(ValueError):
            validate([bad])

    def test_reject_identity_and_duplicate_cases(self):
        bad = self.rows()
        bad[0]["uid"] = "s001"
        with self.assertRaises(ValueError):
            validate(bad)
        duplicate = self.rows()
        duplicate[1]["case_id"] = duplicate[0]["case_id"]
        with self.assertRaises(ValueError):
            validate(duplicate)

    def test_empty_data_has_no_effect_claim(self):
        report = summarize([])
        self.assertEqual(report["status"], "insufficient_sample")
        self.assertIsNone(report["groups"]["card"]["mean_review_seconds"])


if __name__ == "__main__":
    unittest.main()
