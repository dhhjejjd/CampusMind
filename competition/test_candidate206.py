"""python -B -m unittest competition.test_candidate206"""
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
import zipfile

from competition import candidate206 as candidate

SPEC = importlib.util.spec_from_file_location(
    "blind_review_candidate_check", candidate.ROOT / "competition/blind-review/check.py"
)
BLIND = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BLIND)


class CandidateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = candidate.collect(candidate.ROOT)
        cls.blob = candidate.pack(cls.parts)

    def test_build_inputs_only(self):
        for name in ("pom.xml", "package-lock.json", "build-ui.cjs",
                     "src/main/java/campus/controller/StudyLab.java", "src/main/java/campus/service/WishBudget.java",
                     "src/main/webapp/WEB-INF/study-help.sql", "src/test/java/campus/StudyReviewTest.java",
                     "ui/src/components/HelpDesk.vue", "ui/twin/panel.js", "android/AndroidManifest.xml",
                     "android/src/Main.java", "android/tools/bootstrap.py", "android/tools/Sign.java"):
            self.assertIn(name, self.parts)
        self.assertNotIn(b"INSERT INTO", self.parts["init.sql"])
        self.assertEqual(b"# No accounts supplied.\n", self.parts["src/main/resources/demo-accounts.tsv"])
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
                       "someone@example.com", "1"+"3"*10, "https://test.edu.invalid/upc.edu.cn",
                       "唐岛湾", r"\u5510\u5c9b\u6e7e", "sk-"+"X"*40, "\x00"):
            with self.assertRaises(ValueError):
                candidate.inspect("ui/src/views/Login.vue", sample)
        checked = candidate.redact("ui/index.html", "中国石油大学（华东） · 唐岛湾校区 /assets/upc-geo.json")
        self.assertEqual(checked, "示例校园 · 示例校区 /assets/example-geo.json")
        candidate.inspect("ui/index.html", checked)

    def test_no_automatic_authorization(self):
        result = candidate.report(self.blob, self.parts, {"status": 0, "hits": {}})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["publishable"])
        self.assertIn("third_party_licenses_and_redistribution", result["blockers"])
        self.assertIn("team_consent_and_competition_clearance", result["blockers"])

    def test_sanitized_candidate_passes_broad_blind_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(io.BytesIO(self.blob)) as archive:
                archive.extractall(root)
            self.assertEqual([], BLIND.findings([root]))
            shore = self.parts["ui/src/assets/styles/shore.css"].decode("utf-8")
            self.assertNotIn("bay.webp", shore)
            self.assertIn("../placeholder.svg", shore)


if __name__ == "__main__":
    unittest.main()
