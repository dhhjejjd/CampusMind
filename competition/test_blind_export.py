#!/usr/bin/env python3
"""python -B competition/test_blind_export.py"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXPORTER_PATH = ROOT / "competition/blind-review/export.py"
CHECKER_PATH = ROOT / "competition/blind-review/check.py"

spec = importlib.util.spec_from_file_location("blind_export321", EXPORTER_PATH)
assert spec and spec.loader
exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)


class BlindExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = json.loads((ROOT / "src/main/webapp/assets/campus-profile.json").read_text("utf-8"))
        cls.android = json.loads((ROOT / "android/assets/profiles/blind-review.json").read_text("utf-8"))
        cls.parts = exporter.collect(ROOT)
        cls.blob = exporter.pack(cls.parts)

    def test_only_neutral_allowlisted_assets_are_exported(self):
        self.assertEqual(set(self.parts), exporter.ALLOWED_PARTS)
        web = json.loads(self.parts["web/campus-profile.json"])
        self.assertEqual({"blind-review"}, set(web["profiles"]))
        self.assertEqual("blind-review", web["default"])
        self.assertEqual(exporter.EXPECTED_PROFILE, web["profiles"]["blind-review"])
        config = json.loads(self.parts["web/campus-config.json"])
        self.assertEqual([], config["featuredEventIds"])
        self.assertEqual({}, config["media"])
        self.assertEqual(6, len(config["venues"]))
        self.assertTrue(all(row["id"].startswith("sample-") for row in config["venues"]))
        joined = "\n".join(data.decode("utf-8") for data in self.parts.values())
        for forbidden in ("中国石油大学", "唐岛湾", "upc.edu.cn", "tdw-", "sk-" + "X" * 24):
            self.assertNotIn(forbidden, joined)

    def test_manifest_and_archive_are_deterministic_and_tamper_evident(self):
        exporter.verify(self.blob, self.parts)
        self.assertEqual(self.blob, exporter.pack(dict(reversed(list(self.parts.items())))))
        manifest = json.loads(self.parts["manifest.json"])
        for name, digest in manifest["files"].items():
            self.assertEqual(digest, hashlib.sha256(self.parts[name]).hexdigest())
        for bad in (self.blob[:-1], self.blob + b"tail"):
            with self.assertRaises(ValueError):
                exporter.verify(bad, self.parts)
        extra = dict(self.parts)
        extra["web/extra.json"] = b"{}"
        with self.assertRaises(ValueError):
            exporter.inspect_parts(extra)
        with zipfile.ZipFile(io.BytesIO(self.blob)) as archive:
            self.assertTrue(all(item.date_time == exporter.STAMP and not item.extra for item in archive.infolist()))

    def test_school_terms_credentials_and_hidden_controls_fail_closed(self):
        bad_values = (
            ("campus", "唐岛湾校区"),
            ("documentTitle", "中国石油大学 · 演示"),
            ("showSchoolName", True),
            ("showSourceLinks", True),
            ("unknown", "hidden field"),
        )
        for key, value in bad_values:
            web = copy.deepcopy(self.web)
            web["profiles"]["blind-review"][key] = value
            with self.assertRaises(ValueError):
                exporter.collect_from(web, self.android)
        android = copy.deepcopy(self.android)
        android["campus"] = "upc.edu.cn"
        with self.assertRaises(ValueError):
            exporter.collect_from(self.web, android)
        for sample in (
            "tdw-gym",
            "tangdao-texture.jpg",
            "sk-" + "Z" * 28,
            "唐\u200b岛湾",
        ):
            self.assertTrue(exporter.scan_text(sample, "negative"))
        parts = dict(self.parts)
        parts["README.txt"] += "\n唐岛湾\n".encode("utf-8")
        with self.assertRaises(ValueError):
            exporter.inspect_parts(parts)

    def test_generated_config_matches_catalog_consumer(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is unavailable")
        script = (
            "const fs=require('fs');"
            "const catalog=require('./src/main/webapp/assets/catalog.js');"
            "const raw=JSON.parse(fs.readFileSync(0,'utf8'));"
            "const value=catalog.parse(raw);"
            "if(value.venues.length!==6||value.featuredEventIds.length!==0)process.exit(1);"
        )
        subprocess.run(
            [node, "-e", script],
            cwd=ROOT,
            input=self.parts["web/campus-config.json"],
            check=True,
        )

    def test_cli_generate_verify_and_recheck_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp)
            subprocess.run(
                [sys.executable, "-B", str(EXPORTER_PATH), "--out", str(out)],
                cwd=ROOT,
                check=True,
                capture_output=True,
            )
            subprocess.run(
                [sys.executable, "-B", str(EXPORTER_PATH), "--out", str(out), "--verify"],
                cwd=ROOT,
                check=True,
                capture_output=True,
            )
            archive = out / exporter.ARCHIVE
            report = json.loads((out / exporter.RECEIPT).read_text("utf-8"))
            self.assertFalse(report["submissionReady"])
            self.assertEqual("AUTOMATED_CHECKS_PASSED", report["status"])
            self.assertIn("human_visual_and_metadata_review", report["manualGates"])
            checked = subprocess.run(
                [sys.executable, "-B", str(CHECKER_PATH), str(archive)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(0, checked.returncode, checked.stderr + checked.stdout)
            self.assertEqual("BLIND_REVIEW_CLEAN=5", checked.stdout.strip())


if __name__ == "__main__":
    unittest.main()
