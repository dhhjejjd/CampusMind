"""Static regressions for CI retry behavior and Android backend triggers."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CiRetry366Tests(unittest.TestCase):
    def test_retry_reuses_built_stack_and_uses_runner_temp_log(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        deploy = (ROOT / "lab/deploy.sh").read_text(encoding="utf-8")
        retry = workflow[workflow.index("Maven Central can answer 429"):workflow.index("Compare three gateway policies")]
        self.assertIn('log="$RUNNER_TEMP/stack-it-$attempt.log"', retry)
        self.assertIn('sh lab/deploy.sh up-existing', retry)
        self.assertNotIn('down --volumes', retry)
        self.assertNotIn('lab/deploy.sh up\n', retry)
        branch = deploy[deploy.index(" up-existing)"):deploy.index(" stop)")]
        self.assertIn("dc up -d --no-build", branch)
        self.assertNotIn("--build", branch)
        self.assertNotIn("down", branch)

    def test_backend_contract_changes_trigger_real_android_workflow(self):
        workflow = (ROOT / ".github/workflows/android.yml").read_text(encoding="utf-8")
        for path in ("src/main/java/**", "src/main/resources/**", "compose.yaml"):
            self.assertIn(f"'{path}'", workflow)
        self.assertNotIn("'src/main/java/campus/StudyLab.java'", workflow)
        self.assertIn("mvn -B -Dtest=AndroidRoutesTest test", workflow)
        self.assertIn("cache: maven", workflow)


if __name__ == "__main__":
    unittest.main()
