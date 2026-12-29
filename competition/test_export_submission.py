"""Run with python -B -m unittest competition.test_export_submission."""
import ast
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import sys
import tempfile
import unittest
from unittest import mock

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from competition import export_submission as review


class SubmissionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = review.collect(review.ROOT)

    def test_empty_schema_keeps_tables_after_standalone_comments(self):
        create = re.compile(r"(?im)^[ \t]*CREATE TABLE (?:IF NOT EXISTS )?(\w+)")
        original = (review.ROOT / "init.sql").read_text(encoding="utf-8")
        exported = self.parts["init.sql"].decode()
        self.assertIn("assistant_preference", create.findall(exported))
        self.assertCountEqual(create.findall(original), create.findall(exported))
        self.assertNotRegex(exported, r"(?im)^\s*(?:--|INSERT|UPDATE|DELETE|USE)\b")

    def test_no_development_worktree_or_credentials(self):
        self.assertIn("src/main/java/campus/Api.java", self.parts)
        self.assertIn("LICENSE", self.parts)
        self.assertIn("src/main/webapp/WEB-INF/study-help.sql", self.parts)
        self.assertIn("src/test/resources/study-help.sql", self.parts)
        for source in ("CampusSecurityChainTest", "CampusSecurityEdgeTest", "BookingFixture",
                       "BookingAttendanceTest", "community/CommunityFixture", "community/StudentPrivacyTest",
                       "web/WebDatabase", "web/WebSession", "web/EventControllerTest"):
            self.assertIn(f"src/test/java/campus/{source}.java", self.parts)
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
        self.assertEqual((review.ROOT / "package.json").read_text("utf-8"), self.parts["package.json"].decode())
        original = json.loads((review.ROOT / "package-lock.json").read_bytes())
        exported = json.loads(self.parts["package-lock.json"])
        for package in original["packages"].values():
            if "github.com" in str(package.get("funding", "")):
                del package["funding"]
        self.assertEqual(original, exported)
        self.assertIn(b"Copyright ZXing authors", self.parts["android/ZXing-LICENSE.txt"])

    def test_ai_runtime_imports_resolve_in_review_tree_and_image(self):
        # Walk imports inside handlers too, where missing modules evade app startup.
        local = {p.stem for p in (review.ROOT / "ai-service").glob("*.py")}
        dockerfile = (review.ROOT / "ai-service/Dockerfile").read_text(encoding="utf8")
        copied = {word for line in dockerfile.splitlines() if line.startswith("COPY ")
                  for word in line.split()[1:-1]}
        pending = {"app", "portable", "worker", "preflight"}
        seen = set()
        while pending:
            module = pending.pop()
            seen.add(module)
            name = module + ".py"
            self.assertIn(name, copied)
            self.assertIn("ai-service/" + name, self.parts)
            tree = ast.parse(self.parts["ai-service/" + name], filename=name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ""]
                else:
                    continue
                pending.update({ref.split(".")[0] for ref in names} & local - seen)

    def test_workflow_db_resources_are_ddl_only_and_shipped(self):
        source = self.parts["src/test/java/campus/agent/AgentWorkflowServiceContractTest.java"].decode()
        paths = re.findall(r"RUNSCRIPT FROM '([^']+)'", source)
        self.assertEqual(2, len(paths))
        self.assertNotIn("lab/", source)
        for path in paths:
            self.assertTrue(path.startswith("src/test/resources/"))
            sql = self.parts[path].decode()
            self.assertIn("CREATE TABLE", sql)
            self.assertNotRegex(sql, r"(?im)^\s*(?:INSERT|MERGE|UPDATE|DELETE|RUNSCRIPT)\b")
            self.assertTrue(all(re.match(r"^CREATE (TABLE|INDEX) ", q.strip())
                                for q in sql.split(";") if q.strip()))

    def test_data_creating_schema_or_unknown_zip_cannot_pass(self):
        for origin in review.WORKFLOW_DDL:
            extra = review.read(review.ROOT, origin) + "\nCREATE TABLE sample(id INT) AS VALUES (1);"
            with mock.patch.object(review, "read", return_value=extra):
                with self.assertRaisesRegex(ValueError, "unreviewed workflow test DDL"):
                    review.test_schema(review.ROOT, origin)
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)/"source.zip"
            for modification in ({"LICENSE": b"different"}, {"unlisted.txt": b"extra"}):
                archive.write_bytes(review.source.pack({**self.parts, **modification}))
                with self.assertRaises(ValueError):
                    review.check_archive(archive, self.parts)

    def test_profile_or_entrance_drift_blocks_export(self):
        profile = "ui/src/campusProfile.ts"
        changed = (review.ROOT/profile).read_text("utf8").replace("fallback.standard", "fallback['standard']")
        with self.assertRaisesRegex(ValueError, "unknown profile defaults"):
            review.transform(profile, changed)
        for mutation in ("swap", "duplicate", "truncate", "swap-anchor", "string-anchor"):
            geo = json.loads((review.ROOT/review.NEUTRAL_MAP).read_bytes())
            pois = geo["pois"]
            if mutation == "swap":
                pois[0], pois[1] = pois[1], pois[0]
            elif mutation == "swap-anchor":
                pois[0]["anchor"], pois[1]["anchor"] = pois[1]["anchor"], pois[0]["anchor"]
            elif mutation == "string-anchor":
                pois[0]["anchor"] = str(pois[0]["anchor"])
            elif mutation == "duplicate":
                pois[1]["anchor"] = pois[0]["anchor"]
            else:
                del pois[4:]
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                review.neutral_network((review.ROOT/"ui/twin/network.mjs").read_text("utf8"), geo)

    def test_neutral_assets_and_coordinates_are_consistent(self):
        for name, data in self.parts.items():
            self.assertFalse(name.startswith("competition/"))
            self.assertNotRegex(name.encode(), review.REVERSE_FORBIDDEN)
            self.assertNotRegex(data, review.REVERSE_FORBIDDEN, name)
        for name in ("ui/src/shore.css", "ui/src/style.css", "ui/src/Home.vue",
                     review.ASSETS+"campus-layout.css", review.ASSETS+"twin.css", review.ASSETS+"workbench.css"):
            self.assertIn(b"placeholder.svg", self.parts[name], name)
        for name in ("ui/src/Login.vue", "ui/src/services/AccountDesk.vue", "ui/src/DeviceKey.vue",
                     "ui/src/FaceLogin.vue", review.ASSETS+"account.js"):
            self.assertFalse(review.blind.scan_text(self.parts[name].decode(), name), name)
        self.assertTrue(all(v["id"].startswith("sample-") for v in json.loads(self.parts["ui/src/venueExtensions.json"])))
        self.assertNotIn(b"/api/maps/", self.parts["ui/twin/panel.js"])
        self.assertNotIn(b"Google", self.parts["ui/twin/panel.js"])
        guide = self.parts[review.ASSETS+"place-guide.js"].decode().splitlines()[0]
        venues = json.loads(self.parts[review.ASSETS+"campus-config.json"])["venues"]
        self.assertEqual(venues, json.loads(guide.removeprefix("const CampusPlaces=").removesuffix(";")))
        landmarks = json.loads(self.parts[review.ASSETS+"campus-landmarks.json"])["buildings"]
        network = self.parts["ui/twin/network.mjs"].decode()
        points = json.loads(re.search(r"const points = (.+)", network)[1])
        geo = json.loads(self.parts[review.NEUTRAL_MAP])
        self.assertEqual(6, len(landmarks))
        for building, venue, poi in zip(landmarks, venues, geo["pois"][:6], strict=True):
            self.assertEqual(venue["id"], building["id"])
            self.assertEqual(venue["name"], building["name"])
            x, y = geo["points"][str(poi["anchor"])]
            self.assertEqual([(x-720)/20, (y-780)/20], points[building["id"]])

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
        self.assertIn(b"/api/todo", self.parts["android/src/MainTicketUi.java"])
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
        unresolved["android/src/MainTicketUi.java"] = b'api.get("/todo.jsp");'
        with self.assertRaisesRegex(ValueError, "unresolved JSP route"):
            review.verify_client_routes(unresolved)
        missing = dict(self.parts)
        missing["android/src/MainTicketUi.java"] = b'api.get("/compat/missing-route");'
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
            ("MainLoginUi.java", '"/api/auth/register"', '"/api/auth/unknown"'),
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

    def test_external_output_and_both_gates_on_full_default_export(self):
        self.assertEqual("outputs/blind-submission", review.OUT)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "repo"
            root.mkdir()
            external = root.parent / "external"
            sample = {"ui/index.html": b"review"}
            review.export(root, str(external), sample, False)
            review.export(root, str(external), sample, True)
            with self.assertRaises(ValueError):
                review.export(root, str(root/"src"/"private"), sample, False)
            self.assertFalse((root/"src").exists())
            report = review.export(root, review.OUT, self.parts, False, archive=True)
            count = len(self.parts)
            self.assertIn(f"BLIND_REVIEW_CLEAN={count}\nREVERSE_SCAN_FILES={count} HITS=0", report)
            self.assertIn(f"ZIP_BLIND_REVIEW_CLEAN={count}", report)
            self.assertIn(f"ZIP_REVERSE_SCAN_FILES={count} HITS=0", report)
            self.assertEqual(report, review.export(root, review.OUT, self.parts, True, archive=True))
            self.assertEqual(self.parts["SHA256.txt"], (root/review.OUT/"SHA256.txt").read_bytes())

    def test_failed_directory_publication_does_not_leave_a_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            with mock.patch.object(Path, "rename", side_effect=OSError("simulated publication failure")):
                with self.assertRaises(OSError):
                    review.export(root, review.OUT, {"LICENSE": b"review"}, False, archive=True)
            self.assertFalse((root/review.OUT).exists())
            self.assertFalse((root/(review.OUT + ".zip")).exists())

    def test_both_gates_fail_before_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for leak, error in [(b"password=not-for-review", "blind review scan"),
                                (b"github.com", "reverse blind scan")]:
                with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                    review.export(root, review.OUT, {"LICENSE": leak}, False, archive=True)
                self.assertFalse((root/review.OUT).exists())
                self.assertFalse((root/(review.OUT + ".zip")).exists())

    def test_reverse_scan_rejects_each_identity_path_asset_and_binary_leak(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            for token in ("github.com", "DHHJEJJD", "codex@localhost", ".zhixing-campus",
                          "Q:/private/data", r"z:\temp\test", "/home/local/repo", '"/home/local"', *review.PRIVATE_ASSETS):
                with self.subTest(token=token), self.assertRaisesRegex(ValueError, "reverse blind scan"):
                    (tree/"file.bin").write_bytes(b"\xff " + token.encode())
                    review.reverse_scan(tree)
            (tree/"file.bin").rename(tree/"github.com.txt")
            (tree/"github.com.txt").write_bytes(b"neutral")
            with self.assertRaisesRegex(ValueError, "reverse blind scan"):
                review.reverse_scan(tree)


if __name__ == "__main__":
    unittest.main()
