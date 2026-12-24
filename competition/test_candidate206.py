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
                     "ui/src/components/HelpDesk.vue", "ui/src/services/assetGate.ts", "ui/twin/panel.js", "android/AndroidManifest.xml",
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

    def test_original_media_bytes_names_and_references_are_absent(self):
        media = candidate.original_media(candidate.ROOT)
        self.assertGreater(len(media), 0)
        original_hashes = {
            candidate.hashlib.sha256(path.read_bytes()).hexdigest() for path in media
        }
        self.assertFalse(
            original_hashes
            & {candidate.hashlib.sha256(data).hexdigest() for data in self.parts.values()}
        )
        joined = "\n".join(
            data.decode("utf-8") for name, data in self.parts.items() if name != "SHA256.txt"
        ).casefold()
        for path in media:
            if not path.stem.isdigit():
                self.assertFalse(path.name.casefold() in joined, path.name)
            self.assertFalse(
                path.relative_to(candidate.ROOT).as_posix().casefold() in joined,
                path.as_posix(),
            )
        self.assertEqual(
            {"ui/src/placeholder.svg", "src/main/webapp/assets/placeholder.svg"},
            {
                name
                for name in self.parts
                if Path(name).suffix.lower() in candidate.MEDIA_SUFFIXES
            },
        )

    def test_all_repository_asset_forms_rewrite_to_placeholders(self):
        text = candidate.redact(
            "ui/twin/models.js",
            "load('/assets/twin-materials/athletics.webp');"
            "url('/assets/tangdao-guide-217.webp');"
            "url('/assets/tangdao-texture.jpg');"
            "url('../assets/images/bay-217.webp');"
            "url('../images/guide.webp');"
            "img('/assets/shore-mark.svg')",
        )
        self.assertEqual(
            "load('/assets/placeholder.svg');"
            "url('/assets/placeholder.svg');"
            "url('/assets/placeholder.svg');"
            "url('../placeholder.svg');"
            "url('../placeholder.svg');"
            "img('/assets/placeholder.svg')",
            text,
        )

    def test_dynamic_topic_glob_has_no_original_media_pattern(self):
        cover = self.parts["ui/src/components/EventCover.vue"].decode("utf-8")
        self.assertNotIn("topics", cover)
        self.assertNotIn(".webp", cover)
        self.assertIn("Record<string, string>", cover)
        self.assertIn("tiles[String(idx)]", cover)

    def test_dynamic_media_suffix_cannot_bypass_isolation(self):
        for value in (
            "const cover = `${name}.webp`",
            "const icon = '/assets/unknown.jpg'",
            "const brand = '/assets/other.svg'",
            "const venue = `${venue}.glb`",
            "const model = '/assets/twin-models/unknown.glb'",
        ):
            modified = dict(self.parts)
            modified["ui/src/example.ts"] = value.encode("utf-8")
            with self.assertRaises(ValueError):
                candidate.require_media_isolated(modified, candidate.ROOT)

    def test_original_glb_bytes_names_and_paths_cannot_enter_candidate(self):
        models = [
            path for path in candidate.original_media(candidate.ROOT)
            if path.suffix.lower() == ".glb"
        ]
        self.assertEqual(6, len(models))
        for model in models:
            raw = dict(self.parts)
            raw["ui/src/example.bin"] = model.read_bytes()
            with self.assertRaises(ValueError):
                candidate.require_media_isolated(raw, candidate.ROOT)
            name = dict(self.parts)
            name["ui/src/example.ts"] = f"const model = '/assets/twin-models/{model.name}'".encode()
            with self.assertRaises(ValueError):
                candidate.require_media_isolated(name, candidate.ROOT)
            path = dict(self.parts)
            path["ui/src/example.ts"] = model.relative_to(candidate.ROOT).as_posix().encode()
            with self.assertRaises(ValueError):
                candidate.require_media_isolated(path, candidate.ROOT)

    def test_unused_responsive_artwork_plugin_is_removed(self):
        config = self.parts["ui/vite.config.ts"].decode("utf-8")
        self.assertNotIn("responsive-artwork", config)
        self.assertNotIn("guide|bay", config)
        self.assertIn("name: 'war-entry'", config)


if __name__ == "__main__":
    unittest.main()
