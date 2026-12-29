"""Static and failure-mode checks for the bounded Docker Maven build."""
from pathlib import Path
import shutil
import subprocess
import tempfile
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

    def test_maven_exit_code_survives_logging_even_with_stale_war(self):
        # Execute the same shell fragment with only the transport and sleeps replaced.
        fragment = DOCKERFILE.split("RUN --mount=type=cache,target=/root/.m2", 1)[1].split("\nFROM ", 1)[0]
        fragment = fragment.replace("/tmp/campus-maven.log", "build.log")
        shell = shutil.which("sh")
        if not shell:
            git = Path(subprocess.check_output(["git", "--exec-path"], text=True).strip())
            shell = str(git.parents[2] / "bin/sh.exe")
        for message, expected in [("compilation failed", 1), ("status code: 429", 3)]:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "target"
                target.mkdir()
                (target / "ROOT.war").write_bytes(b"stale")
                driver = 'sleep() { :; }\ntimeout() { echo attempt >> tries; echo "' + message + '"; return 1; }\n'
                result = subprocess.run([shell, "-c", driver + fragment], cwd=directory, capture_output=True)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertEqual(len((Path(directory) / "tries").read_text().splitlines()), expected)

    def test_no_sensitive_or_environment_specific_build_inputs(self):
        for token in (".private", "DEEPSEEK_API_KEY", "C:\\Users\\"):
            self.assertNotIn(token, DOCKERFILE)


if __name__ == "__main__":
    unittest.main()
