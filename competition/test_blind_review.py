"""Tests for the broad blind-review source scanner."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "blind_review_check", ROOT / "competition/blind-review/check.py"
)
blind = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(blind)


class BlindReviewTest(unittest.TestCase):
    def test_default_scope_covers_source_competition_and_docs(self):
        self.assertEqual(
            ("README.blind-review.md", "src", "ui", "ai-service", "android", "competition", "docs"),
            blind.DEFAULT_PATHS,
        )
        for suffix in (".java", ".py", ".ts", ".vue", ".js", ".yaml"):
            self.assertIn(suffix, blind.TEXT_SUFFIXES)

    def test_cli_default_and_all_text_expand_to_the_same_broad_scope(self):
        import io
        import sys
        from contextlib import redirect_stdout
        from unittest import mock
        expected = list(blind.DEFAULT_PATHS)
        for arguments in ([], ["--all-text"]):
            with self.subTest(arguments=arguments), \
                 mock.patch.object(blind, "scan_paths", return_value=([], 1)) as scanner, \
                 mock.patch.object(sys, "argv", ["check.py", *arguments]), \
                 redirect_stdout(io.StringIO()) as output:
                self.assertEqual(0, blind.main())
                scanner.assert_called_once_with(expected)
                self.assertEqual("BLIND_REVIEW_CLEAN=1", output.getvalue().strip())

    def test_code_suffixes_terms_and_credentials_are_detected_without_echoing_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {
                "A.java": 'String school = "中石大";\n',
                "B.vue": "const city = '青岛';\n",
                "C.yaml": "region: upc\n",
                "D.py": 'password="syntheticValue"\n',
                "E.ts": 'const token = "github_pat_' + "A" * 24 + '";\n',
                "F.json": '{"jwt":"eyJabcdefgh.eyJklmnopqr.signature123"}\n',
                "G.vue": "<FaceLogin @password=\"switchTo('login')\" />\n",
                "H.properties": "password=rawSecret123\n",
                "Dockerfile": "ENV region=青岛\n",
                "dist/app.js": 'const key = "ghp_' + "B" * 24 + '";\n',
                "safe.md": "generic campus workflow\n",
            }
            for name, body in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(body, encoding="utf-8")
            result = blind.findings([root])
            joined = "\n".join(result)
            self.assertIn("A.java:1: school-specific term", joined)
            self.assertIn("B.vue:1: school-specific term", joined)
            self.assertIn("C.yaml:1: school-specific term", joined)
            self.assertIn("D.py:1: credential-like value", joined)
            self.assertIn("E.ts:1: credential-like value", joined)
            self.assertIn("F.json:1: credential-like value", joined)
            self.assertIn("H.properties:1: credential-like value", joined)
            self.assertIn("Dockerfile:1: school-specific term", joined)
            self.assertIn("dist/app.js:1: credential-like value", joined)
            self.assertNotIn("G.vue", joined)
            self.assertNotIn("safe.md", joined)
            self.assertNotIn("syntheticValue", joined)
            self.assertNotIn("github_pat_", joined)


if __name__ == "__main__":
    unittest.main()
