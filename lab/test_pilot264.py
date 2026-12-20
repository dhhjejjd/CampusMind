import unittest
from lab.pilot264 import summarize, validate

class PilotEvidenceTests(unittest.TestCase):
    def rows(self):
        return [
            {"case_id":"case-a01","group":"baseline","consent":True,"completed":True,"followup_completed":False,"time_seconds":60,"unresolved_reason":"","withdrawn":False},
            {"case_id":"case-a02","group":"assistant","consent":True,"completed":True,"followup_completed":True,"time_seconds":40,"unresolved_reason":"","withdrawn":False},
            {"case_id":"case-a03","group":"campus","consent":True,"completed":False,"followup_completed":False,"time_seconds":80,"unresolved_reason":"未找到安排","withdrawn":False},
        ]
    def test_summary_keeps_denominators_and_marks_small_sample(self):
        report = summarize(self.rows())
        self.assertEqual(report["status"], "insufficient_sample")
        self.assertEqual(report["groups"]["assistant"]["followup_completed"], 1)
        self.assertEqual(report["groups"]["campus"]["unresolved_reasons"], {"未找到安排": 1})
    def test_invalid_and_withdrawn_cases_are_rejected(self):
        bad = self.rows(); bad[0]["case_id"] = "student-123"
        with self.assertRaises(ValueError): validate(bad)
        bad = self.rows(); bad[0]["withdrawn"] = True
        bad[0]["completed"] = True
        with self.assertRaises(ValueError): validate(bad)
    def test_empty_data_has_no_effect_claim(self):
        self.assertEqual(summarize([])["status"], "insufficient_sample")

if __name__ == '__main__': unittest.main()
