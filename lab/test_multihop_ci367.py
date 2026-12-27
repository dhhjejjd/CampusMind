"""Static guard that the archived multihop receipt runs after Python dependencies."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MultihopCiGateTests(unittest.TestCase):
    def test_verify_step_follows_ai_service_dependency_install(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        install = "pip install -r ai-service/test-requirements.txt"
        command = "python -B competition/daily-ai/multihop/verify_run.py"
        self.assertIn(install, workflow)
        self.assertIn(command, workflow)
        self.assertLess(workflow.index(install), workflow.index(command))


if __name__ == "__main__":
    unittest.main()
