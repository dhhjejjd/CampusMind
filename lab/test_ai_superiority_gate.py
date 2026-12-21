import unittest

from lab.blind262 import CORPUS, Output, paired_comparison, rule, superiority_gate


class AISuperiorityGateTest(unittest.TestCase):
    def test_current_style_candidate_is_rejected(self):
        """A candidate that regresses any baseline case cannot be called superior."""
        candidate = lambda case: Output(
            {"venue-02": "handoff"}.get(case.case_id, "abstain"),
            0.7,
            5,
            True,
        )
        comparison = paired_comparison(CORPUS, rule, candidate)
        self.assertGreaterEqual(comparison["candidate_losses"], 1)
        with self.assertRaises(AssertionError):
            superiority_gate(comparison)

    def test_gate_requires_a_real_paired_net_gain(self):
        """The gate passes only for a candidate that fixes the baseline miss."""
        candidate = lambda case: Output(case.expected, 0.9, 5, True)
        comparison = paired_comparison(CORPUS, rule, candidate)
        self.assertEqual(comparison["candidate_wins"], 1)
        self.assertEqual(comparison["candidate_losses"], 0)
        self.assertEqual(comparison["net_gain"], 1)
        superiority_gate(comparison)


if __name__ == "__main__":
    unittest.main()
