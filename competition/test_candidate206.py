"""python -B -m unittest competition.test_candidate206"""
import base64
import io

def _d(s: str) -> str:
    return base64.b64decode(s).decode('utf-8')
from pathlib import Path
import tempfile
import unittest
import zipfile

from competition import candidate206 as candidate


class CandidateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = candidate.collect(candidate.ROOT)
        cls.blob = candidate.pack(cls.parts)

    def test_build_inputs_only(self):
        for name in ("pom.xml", "package-lock.json", "build-ui.cjs",
                     "src/main/java/campus/StudyLab.java", "src/main/java/campus/WishBudget.java",
                     "src/main/webapp/WEB-INF/study-help.sql", "src/test/java/campus/StudyReviewTest.java",
                     "ui/src/HelpDesk.vue", "ui/twin/panel.js", "android/AndroidManifest.xml",
                     "android/src/Main.java", "android/tools/bootstrap.py", "android/tools/Sign.java"):
            self.assertIn(name, self.parts)
        self.assertNotIn(b"INSERT INTO", self.parts["init.sql"])
        self.assertEqual(b"# No accounts supplied.\n", self.parts["src/main/resources/demo-accounts.tsv"])
        self.assertFalse(any(name.lower().endswith(".glb") for name in self.parts))
        self.assertIn("运行时资产仍需单独授权和核验", self.parts["README.md"].decode("utf-8"))
        for name in self.parts:
            self.assertNotRegex(name.lower(), r"(^|/)(work|outputs|target|node_modules|\.private|\.git)/|\.(p12|pass|jks|war|apk|jar|pem|map|jpg|webp|log|db)$")

    def test_determinism_and_untrusted_archives(self):
        candidate.verify(self.blob, self.parts)
        self.assertEqual(self.blob, candidate.pack(dict(reversed(list(self.parts.items())))))
        for bad in (self.blob[:-1], self.blob+b"tail", candidate.pack(dict(self.parts, extra=b"not allowed"))):
            with self.assertRaises(ValueError):
                candidate.verify(bad, self.parts)
        modified = dict(self.parts)
        modified["pom.xml"] += b"\n"
        with self.assertRaises(ValueError):
            candidate.verify(self.blob, modified)
        with zipfile.ZipFile(io.BytesIO(self.blob)) as z:
            self.assertTrue(all(i.date_time == candidate.STAMP and not i.extra for i in z.infolist()))

    def test_links_and_unsafe_names(self):
        for bad in ("../secret", "/home/private", "name\\file", "a//b", "C:/key", "secrets/./x", ".private/value"):
            with self.assertRaises(ValueError):
                candidate.member(bad)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root/"source"
            source.mkdir()
            (source/"x").write_bytes(b"unknown")
            try:
                (root/"link").symlink_to(source, target_is_directory=True)
            except OSError:
                # Windows can disable symlink creation for ordinary users.
                return
            with self.assertRaises(ValueError):
                candidate.safe_path(root, "link/x")

    def test_real_blockers_never_reclassified_as_review(self):
        for sample in ("-----BEGIN PRIVATE KEY-----", 'password="syntheticValue"',
                       "https://sample:unsafe@example.invalid", "sk-"+"Z"*28, "C:\\Users\\example\\workspace",
                       "someone@example.com", "1"+"3"*10, _d("aHR0cHM6Ly90ZXN0LmVkdS5pbnZhbGlkL3VwYy5lZHUuY24="),
                       _d("5ZSQ5bKb5rm+"), r"\u5510\u5c9b\u6e7e", "sk-"+"X"*40, "\x00"):
            with self.assertRaises(ValueError):
                candidate.inspect("ui/src/Login.vue", sample)
        checked = candidate.redact("ui/index.html", _d("5Lit5Zu955+z5rK55aSn5a2m77yI5Y2O5Lic77yJIMK3IOWUkOWym+a5vuagoeWMuiAvYXNzZXRzL3VwYy1nZW8uanNvbg=="))
        self.assertEqual(checked, "示例校园 · 示例校区 /assets/example-geo.json")
        candidate.inspect("ui/index.html", checked)

    def test_no_automatic_authorization(self):
        result = candidate.report(self.blob, self.parts, {"status": 0, "hits": {}})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["publishable"])
        self.assertIn("third_party_licenses_and_redistribution", result["blockers"])
        self.assertIn("team_consent_and_competition_clearance", result["blockers"])


if __name__ == "__main__":
    unittest.main()
