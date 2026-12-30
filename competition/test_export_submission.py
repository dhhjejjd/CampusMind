"""Run with python -B -m unittest competition.test_export_submission."""
import ast
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import stat
import struct
import sys
import tempfile
import unittest
from unittest import mock
import zipfile
import zlib

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from competition import export_submission as review


class InnovationFrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gallery = review.collect_innovation_frames(review.ROOT)
        cls.manifest = cls.gallery[review.FRAME_MANIFEST]
        cls.frames = {name: cls.gallery[name] for name in review.FRAME_PNGS}

    @staticmethod
    def chunk(kind, payload=b""):
        return (struct.pack(">I4s", len(payload), kind) + payload
                + struct.pack(">I", zlib.crc32(kind + payload)))

    @classmethod
    def png(cls, raw, *, color=3, palette=b"\x01\x02\x03", width=1280, tail=b""):
        header = struct.pack(">IIBBBBB", width, 800, 8, color, 0, 0, 0)
        stream = zlib.compress(raw) + tail
        return (b"\x89PNG\r\n\x1a\n" + cls.chunk(b"IHDR", header)
                + (cls.chunk(b"PLTE", palette) if palette else b"")
                + cls.chunk(b"IDAT", stream[:2]) + cls.chunk(b"IDAT", stream[2:])
                + cls.chunk(b"IEND"))

    def test_filter_reconstruction_and_palette_produce_the_same_rgb_commitment(self):
        pixel = b"\x01\x02\x03"
        row = pixel * 1280
        unfiltered = b"\x00" + row
        raw = (unfiltered + b"\x01" + pixel + bytes(3837) + b"\x02" + bytes(3840)
               + b"\x03\x01\x01\x02" + bytes(3837) + b"\x04" + bytes(3840) + unfiltered * 795)
        expected = hashlib.sha256(row * 800).hexdigest()
        self.assertEqual(expected, review.verify_innovation_png(self.png(raw, color=2, palette=None)))
        self.assertEqual(expected, review.verify_innovation_png(self.png(bytes(1281 * 800))))

    def test_crc_order_palette_filters_and_compressed_stream_are_strict(self):
        raw = bytes(1281 * 800)
        valid = self.png(raw)
        for kind in (b"tEXt", b"iTXt", b"zTXt", b"tRNS", b"eXIf", b"acTL", b"iCCP"):
            with self.subTest(chunk=kind), self.assertRaisesRegex(ValueError, "metadata PNG chunk"):
                review.verify_innovation_png(valid[:-12] + self.chunk(kind, b"hidden") + valid[-12:])
        for label, bad in {
            "crc": valid[:-1] + b"\0", "trailing": valid + b"extra", "truncated": valid[:-12],
            "duplicate-header": valid[:33] + valid[8:], "duplicate-palette": valid[:48] + valid[33:],
            "late-palette": valid[:33] + valid[48:-12] + valid[33:48] + valid[-12:],
            "missing-palette": self.png(raw, palette=None), "extra-palette": self.png(raw, palette=bytes(range(6))),
            "duplicate-colors": self.png(b"\0\1" + raw[2:], palette=bytes(6)),
            "palette-range": self.png(b"\0\1" + raw[2:]), "invalid-filter": self.png(b"\5" + raw[1:]),
            "short": self.png(raw[:-1]), "oversized": self.png(raw * 4),
            "zlib-tail": self.png(raw, tail=b"hidden"), "second-stream": self.png(raw, tail=zlib.compress(raw)),
            "wrong-width": self.png(raw, width=1279), "alpha": self.png(raw, color=6),
            "rgb-optional-palette": self.png(bytes(3841 * 800), color=2),
        }.items():
            with self.subTest(case=label), self.assertRaises(ValueError):
                review.verify_innovation_png(bad)

    def test_strict_manifest_schema_and_escaped_captions_even_with_a_changed_file_pin(self):
        for field, value in (
            ("schemaVersion", True), ("profile", "standard"), ("totalFrames", 6.0),
            ("totalBytes", 0), ("viewport", {"width": 1280, "height": 799}), ("extra", "hidden"),
            ("frames", []), ("row.file", "../other.png"), ("row.width", 1280.0),
            ("row.height", 801), ("row.bytes", 1), ("row.sha256", "a" * 64),
            ("row.sceneId", "wrong-scene"), ("row.pngChunks", ["IHDR"]), ("row.extra", 1),
            ("row.caption", ""), ("row.caption", "sample\u200btext"),
            ("row.caption", "test@example.com"), ("row.caption", "github.com"),
        ):
            manifest = json.loads(self.manifest)
            target = manifest["frames"][0] if field.startswith("row.") else manifest
            target[field.removeprefix("row.")] = value
            data = json.dumps(manifest).encode()
            with self.subTest(field=field, value=value), mock.patch.object(
                    review.blind, "FRAME_MANIFEST_SHA256", hashlib.sha256(data).hexdigest()), self.assertRaises(ValueError):
                review.verify_innovation_manifest(data, self.frames)
        duplicate = self.manifest.replace(b"{", b'{"schemaVersion":1,', 1)
        with mock.patch.object(review.blind, "FRAME_MANIFEST_SHA256", hashlib.sha256(duplicate).hexdigest()):
            with self.assertRaises(ValueError):
                review.verify_innovation_manifest(duplicate, self.frames)
        for mutation in (self.manifest + b" ", b"\xef\xbb\xbf" + self.manifest):
            with self.assertRaises(ValueError):
                review.verify_innovation_manifest(mutation, self.frames)

    def test_self_signed_replacement_also_fails_with_a_changed_binary_pin(self):
        key = review.FRAME_PNGS[0]
        forged = self.png(bytes(1281 * 800))
        manifest = json.loads(self.manifest)
        digest = hashlib.sha256(forged).hexdigest()
        manifest["totalBytes"] += len(forged) - len(self.frames[key])
        manifest["frames"][0].update(bytes=len(forged), sha256=digest,
                                     pngChunks=["IDAT", "IEND", "IHDR", "PLTE"])
        data = json.dumps(manifest).encode()
        with self.assertRaisesRegex(ValueError, "unreviewed binary"):
            review.verify_innovation_manifest(data, {**self.frames, key: forged})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root/review.FRAME_DIR).mkdir(parents=True)
            for name, blob in {**self.gallery, key: forged, review.FRAME_MANIFEST: data}.items():
                (root/name).write_bytes(blob)
            self.assertTrue(review.blind.scan_directory(root)[0])
            with mock.patch.dict(review.BINARY_ASSETS, {key: digest}), mock.patch.object(
                    review.blind, "FRAME_MANIFEST_SHA256", hashlib.sha256(data).hexdigest()):
                with self.assertRaisesRegex(ValueError, "unreviewed innovation frame pixels"):
                    review.collect_innovation_frames(root)

    def test_standalone_gallery_directory_and_zip_require_all_and_only_approved_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            directory = root/review.FRAME_DIR
            directory.mkdir(parents=True)
            for name, blob in self.gallery.items():
                (root/name).write_bytes(blob)
            self.assertEqual(([], 7), review.blind.scan_paths([str(directory)]))
            self.assertEqual(([], 7), review.blind.scan_paths([str(root)]))
            archive = root/"review.zip"
            archive.write_bytes(review.source.pack(self.gallery))
            self.assertEqual(([], 7), review.blind.scan_archive(archive))
            archive.unlink()
            for extra in ("extra.json", "copy.png", "__pycache__"):
                with self.subTest(extra=extra):
                    p = directory/extra
                    if extra == "__pycache__":
                        p.mkdir()
                    else:
                        p.write_bytes(b"extra")
                    self.assertTrue(review.blind.scan_directory(root)[0])
                    with self.assertRaises(ValueError):
                        review.collect_innovation_frames(root)
                    if p.is_dir():
                        p.rmdir()
                    else:
                        p.unlink()
            for name in self.gallery:
                with self.subTest(missing=name):
                    (root/name).unlink()
                    self.assertTrue(review.blind.scan_directory(directory)[0])
                    with self.assertRaises(ValueError):
                        review.collect_innovation_frames(root)
                    (root/name).write_bytes(self.gallery[name])
                    incomplete = {k: v for k, v in self.gallery.items() if k != name}
                    archive.write_bytes(review.source.pack(incomplete))
                    self.assertTrue(review.blind.scan_archive(archive)[0])
            missing_gallery = {"SHA256.txt": b"review", review.WORLD: (review.ROOT/review.WORLD).read_bytes()}
            archive.write_bytes(review.source.pack(missing_gallery))
            self.assertTrue(review.blind.scan_archive(archive)[0])
            with self.assertRaisesRegex(ValueError, "incomplete frame set"):
                review.scan_entries(missing_gallery.items())
            for name in ("docs/report.md", "other/docs/innovation-frames/manifest.json",
                         "docs/innovation-frames/extra.txt", "DOCS/innovation-frames/manifest.json"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    review.scan_entries([(name, b"extra")])

    def test_linked_files_directories_and_archive_members_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            directory = root/review.FRAME_DIR
            directory.mkdir(parents=True)
            for name, blob in self.gallery.items():
                (root/name).write_bytes(blob)
            for key in (review.FRAME_MANIFEST, review.FRAME_PNGS[0]):
                p = root/key
                link = root/"alias"
                link.hardlink_to(p)
                with self.assertRaises(ValueError):
                    review.collect_innovation_frames(root)
                self.assertTrue(review.blind.scan_directory(directory)[0])
                link.unlink()
            archive = root/"review.zip"
            with zipfile.ZipFile(archive, "w") as bundle:
                for name, blob in self.gallery.items():
                    info = zipfile.ZipInfo(name)
                    if name == review.FRAME_PNGS[0]:
                        info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    bundle.writestr(info, blob)
            self.assertTrue(review.blind.scan_archive(archive)[0])
            original = directory.with_name("copy")
            directory.rename(original)
            try:
                directory.symlink_to(original, target_is_directory=True)
            except OSError:
                # Windows accounts without symlink privileges still exercise the reparse-point guard.
                self.assertTrue(review.blind.linked(mock.Mock(st_mode=stat.S_IFDIR, st_file_attributes=1024)))
            else:
                with self.assertRaises(ValueError):
                    review.collect_innovation_frames(root)
                self.assertTrue(review.blind.scan_paths([str(directory)])[0])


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
            if key not in review.FRAME_MEMBERS:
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

    def test_innovation_frames_shipped_and_metadata_free(self):
        expected = {"docs/innovation-frames/" + name for name in (
            "manifest.json", "01-composite-partial-confirm.png", "02-undo-and-revision-guard.png",
            "03-anti-hijack-qa.png", "04-offline-ocr-preview.png", "05-3d-venue-route.png",
            "06-mobile-or-fallback.png",
        )}
        self.assertEqual(expected, {k for k in self.parts if k.startswith("docs/")})
        for key in expected:
            self.assertEqual((review.ROOT/key).read_bytes(), self.parts[key])
        manifest = json.loads(self.parts["docs/innovation-frames/manifest.json"])
        self.assertEqual("blind-review", manifest["profile"])
        self.assertEqual(6, len(manifest["frames"]))
        for item in manifest["frames"]:
            key = "docs/innovation-frames/" + item["file"]
            self.assertIn(key, self.parts)
            blob = self.parts[key]
            self.assertLessEqual(len(blob), 250 * 1024)
            self.assertEqual((1280, 800), (item["width"], item["height"]))
            self.assertEqual(item["bytes"], len(blob))
            self.assertEqual(item["sha256"], hashlib.sha256(blob).hexdigest())
            self.assertEqual(review.FRAME_RGB_SHA256[item["file"]], review.verify_innovation_png(blob))

        # Injecting a PNG tEXt metadata chunk before IEND must be rejected
        sample = self.parts["docs/innovation-frames/01-composite-partial-confirm.png"]
        payload = b"Software\x00Playwright"
        text_chunk = (struct.pack(">I4s", len(payload), b"tEXt") + payload
                      + struct.pack(">I", zlib.crc32(b"tEXt" + payload) & 0xFFFFFFFF))
        tampered = sample[:-12] + text_chunk + sample[-12:]
        with self.assertRaisesRegex(ValueError, "metadata PNG chunk"):
            review.verify_innovation_png(tampered)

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
