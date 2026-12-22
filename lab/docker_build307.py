"""Static and failure-mode checks for the bounded Docker Maven build."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")


class DockerBuildContract(unittest.TestCase):
    def test_uses_pinned_mirror_and_cache(self):
        self.assertIn("central205.xml", DOCKERFILE)
        self.assertIn("--mount=type=cache,target=/root/.m2", DOCKERFILE)

    def test_has_bounded_timeout_and_retry_count(self):
        self.assertRegex(DOCKERFILE, r"timeout --signal=TERM 900s mvn")
        self.assertRegex(DOCKERFILE, r"for delay in 0 5 15")
        self.assertNotIn("while true", DOCKERFILE)

    def test_non_transient_failure_is_not_retried(self):
        self.assertIn("non-transient reason", DOCKERFILE)
        self.assertIn("target/ROOT.war is missing", DOCKERFILE)
        self.assertRegex(DOCKERFILE, r"Could not transfer artifact")

    def test_no_sensitive_or_environment_specific_build_inputs(self):
        for token in (".private", "DEEPSEEK_API_KEY", "C:\\Users\\"):
            self.assertNotIn(token, DOCKERFILE)


if __name__ == "__main__":
    unittest.main()
