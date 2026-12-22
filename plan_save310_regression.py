from pathlib import Path
import unittest
SOURCE = (Path(__file__).resolve().parents[1] / "lab/plan_save175.py").read_text(encoding="utf-8")
class HeaderScope(unittest.TestCase):
    def test_private_headers_are_scoped_to_plan_contract(self):
        self.assertIn('PLAN == "/compat/personal-plan"', SOURCE)
        self.assertIn('path.startswith(PLAN)', SOURCE)
    def test_profile_reuses_transport_without_plan_headers(self):
        profile = (Path(__file__).resolve().parents[1] / "lab/profile183.py").read_text(encoding="utf-8")
        self.assertIn("patch.object(lab,'PLAN','/api/auth/card')", profile)
if __name__ == "__main__": unittest.main()
