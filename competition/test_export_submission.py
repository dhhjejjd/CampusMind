"""Run with python -B -m unittest competition.test_export_submission."""
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import sys
import tempfile
import unittest

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from competition import export_submission as review


class SubmissionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = review.collect(review.ROOT)

    def test_no_development_worktree_or_credentials(self):
        self.assertIn("src/main/java/campus/Api.java", self.parts)
        self.assertIn("LICENSE", self.parts)
        self.assertIn("src/main/webapp/WEB-INF/study-help.sql", self.parts)
        self.assertIn("src/test/resources/study-help.sql", self.parts)
        self.assertIn("ai-service/graph_rag.py", self.parts)
        self.assertIn("ai-service/policy_snapshot.py", self.parts)
        # An anonymous export must still serve the exact public graph without any test labels.
        graph = self.parts["ai-service/policy_graph.json"]
        self.assertEqual("2e69c94fe86b1b458e2a967f7cff966286d3cc15e83519c397e39d0489014232",
                         hashlib.sha256(graph).hexdigest())
        self.assertEqual(50, len({row["docId"] for row in json.loads(graph)["clauses"]}))
        self.assertIn("local-llm/server.mjs", self.parts)
        self.assertIn("campus-inference/server.mjs", self.parts)
        self.assertIn("android/src/Main.java", self.parts)
        self.assertEqual(b"# No accounts supplied.\n", self.parts["src/main/resources/demo-accounts.tsv"])
        self.assertNotIn(b"INSERT INTO", self.parts["init.sql"])
        for key, data in self.parts.items():
            self.assertNotRegex(key, r"(^|/)(\.git|\.github|lab|docs|blender-project|work|outputs|target|node_modules)/")
            if key not in review.BINARY_ASSETS:
                self.assertNotRegex(key, r"(?i)\.(jsp|p12|jks|env|war|apk|jar|map|blend|db|log|pem)$")
                self.assertNotRegex(data.decode(), review.LEGACY)
            if key.startswith("ui/"):
                self.assertNotRegex(key, r"\d{3}")
                self.assertNotRegex(data.decode(), review.BATCH)
            if key.startswith(("android/", "src/test/")):
                self.assertNotRegex(key, r"\d{3}")
                self.assertNotRegex(data.decode(), review.TEST_BATCH)
        for name in ("package.json", "package-lock.json"):
            self.assertEqual((review.ROOT/name).read_text("utf-8"), self.parts[name].decode())

    def test_review_profile_and_demo_layout(self):
        android = json.loads(self.parts[review.ANDROID_PROFILE])
        web = json.loads(self.parts[review.ASSETS+"campus-profile.json"])
        self.assertEqual({"blind-review": android}, web["profiles"])
        self.assertEqual("blind-review", web["default"])
        self.assertFalse(android["showSchoolName"] or android["showSourceLinks"])
        self.assertIn(b"profile='blind-review'", self.parts["android/build.py"])
        self.assertNotIn(b"localStorage", self.parts["ui/src/campusProfile.ts"])
        self.assertNotIn(b"google.com/maps", self.parts["ui/twin/panel.js"])
        geo = json.loads(self.parts[review.ASSETS+"campus-geo.json"])
        places = json.loads(self.parts[review.ASSETS+"campus-config.json"])["venues"]
        self.assertNotIn("bbox", geo)
        self.assertEqual({v["name"] for v in places}, set(android["venueAliases"]))
        self.assertTrue(all(str(p["anchor"]) in geo["points"] for p in geo["pois"]))
        anchors = {p["anchor"] for p in geo["pois"]}
        reached_nodes = {geo["pois"][0]["anchor"]}
        for _ in geo["points"]:
            for a, b, _ in geo["roads"]:
                if a in reached_nodes or b in reached_nodes:
                    reached_nodes.update((a, b))
        self.assertEqual(anchors, reached_nodes & anchors)

    def test_module_renames_and_typescript_imports(self):
        imports = re.compile(r"""(?:\bfrom\s*|\bimport\s*(?:\(\s*)?)['"](\.[^'"]+)['"]""")
        import posixpath
        for key, data in self.parts.items():
            if not key.startswith("ui/src/") or not key.endswith((".ts", ".vue")):
                continue
            parent = posixpath.dirname(key)
            for ref in imports.findall(data.decode()):
                path = posixpath.normpath(posixpath.join(parent, ref))
                self.assertTrue(any(path+ext in self.parts for ext in ("", ".ts", ".js", ".vue")), (key,ref))
        for name in review.source.allowed():
            if name.startswith("ui/src/"):
                self.assertIn(review.rename(name), self.parts)

    def test_exported_clients_use_declared_rest_routes(self):
        review.verify_client_routes(self.parts)
        self.assertIn(b"/api/todo", self.parts["android/src/Main.java"])
        self.assertIn(b"/api/study-help", self.parts["android/src/HelpApi.java"])
        self.assertIn(b"/compat/student-chat", self.parts["ui/src/Chat.vue"])
        self.assertIn(b"/compat/alerts", self.parts["ui/src/AssistantAlerts.vue"])
        self.assertIn("src/main/webapp/assets/campus-world-neutral.glb", self.parts)
        self.assertIn(b"/assets/campus-world-neutral.glb", self.parts["ui/src/GeoScene.ts"])
        self.assertNotIn(b"campus-world-v3.glb", self.parts["ui/src/GeoScene.ts"])
        self.assertEqual(5, sum(name.endswith(".webp") for name in self.parts if name.startswith("src/main/webapp/assets/pbr/")))
        for name, data in self.parts.items():
            if name.startswith(review.CLIENT_PREFIXES) and name not in review.BINARY_ASSETS:
                self.assertNotRegex(data.decode(), review.LEGACY_ROUTE, name)

        unresolved = dict(self.parts)
        unresolved["android/src/Main.java"] = b'api.get("/todo.jsp");'
        with self.assertRaisesRegex(ValueError, "unresolved JSP route"):
            review.verify_client_routes(unresolved)
        missing = dict(self.parts)
        missing["android/src/Main.java"] = b'api.get("/compat/missing-route");'
        with self.assertRaisesRegex(ValueError, "no backend mapping"):
            review.verify_client_routes(missing)

    def test_export_rejects_wrong_methods_commented_routes_and_dynamic_path_drift(self):
        self.assertIn(b"'/compat/'", self.parts["ui/vite.config.ts"])
        self.assertIn("src/test/java/campus/AndroidRoutesTest.java", self.parts)
        for tail, before, after in (
            ("Demand.java", '@PostMapping({"/compat/demand"', '@GetMapping({"/compat/demand"'),
            ("CampusController.java", '@RequestMapping(value = {"/compat/todo"', '// @RequestMapping(value = {"/compat/todo"'),
            ("RoundController.java", '@PostMapping(value="/api/rounds"', '@GetMapping(value="/api/rounds"'),
            ("AiController.java", '/{id}/preview"', '/{id}/removed"'),
            ("Main.java", '"/api/auth/register"', '"/api/auth/unknown"'),
            ("LibraryApi.java", '"/personal/"', '"/personalx/"'),
        ):
            with self.subTest(source=tail):
                key, = [k for k in self.parts if k.endswith("/" + tail) and before.encode() in self.parts[k]]
                changed = {**self.parts, key: self.parts[key].replace(before.encode(), after.encode())}
                with self.assertRaises(ValueError):
                    review.verify_client_routes(changed)

    def test_reviewed_bindings_do_not_allow_secrets(self):
        for secret in ("password='syntheticPassword'", "sk-"+"Z"*28, "test@example.com",
                       str(PureWindowsPath("C:/", "Users", "sample", "project")), "a\u200bw", "zx-session",
                       "bbox=123.12345,35.12345"):
            with self.subTest(secret=secret[:2]), self.assertRaises(ValueError):
                review.scan("ui/src/Login.vue", "password: pass.value }\n" + secret)

    def test_manifest_commitment(self):
        expected = "".join(hashlib.sha256(data).hexdigest() + "  " + key + "\n"
                           for key, data in sorted(self.parts.items()) if key != "SHA256.txt")
        self.assertEqual(expected.encode(), self.parts["SHA256.txt"])

    def test_no_overwrite_no_unknown_or_altered_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            out = "outputs/tree"
            parts = {"ui/index.html": b"review"}
            review.export(root, out, parts, False)
            review.export(root, out, parts, True)
            with self.assertRaises(ValueError):
                review.export(root, out, parts, False)
            for bad in ("../escape", "outputs/../secret", "src/main/webapp", "outputs/.git", "outputs\\tree"):
                with self.assertRaises(ValueError):
                    review.export(root, bad, parts, False)
            extra = root/out/"secrets"
            extra.mkdir()
            with self.assertRaises(ValueError):
                review.export(root, out, parts, True)
            extra.rmdir()
            (root/out/"ui/index.html").write_bytes(b"modify")
            with self.assertRaises(ValueError):
                review.export(root, out, parts, True)

    def test_no_link_substitution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root/"outputs").mkdir()
            (root/"private").mkdir()
            try:
                (root/"outputs/link").symlink_to(root/"private", target_is_directory=True)
            except OSError:
                # Hard links are also disallowed on machines without symlink permission.
                (root/"private/source").write_bytes(b"review")
                (root/"outputs/link").hardlink_to(root/"private/source")
                with self.assertRaises(ValueError):
                    review.read(root, "outputs/link")
            else:
                with self.assertRaises(ValueError):
                    review.export(root, "outputs/link/out", {"a": b"bytes"}, False)
                self.assertFalse((root/"private/out").exists())


if __name__ == "__main__":
    unittest.main()
