#!/usr/bin/env python3
"""python -B competition/test_blind_check.py"""
from __future__ import annotations

import base64
import importlib.util

def _d(s: str) -> str:
    return base64.b64decode(s).decode('utf-8')
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
CHECKER_PATH = ROOT / "competition/blind-review/check.py"

spec = importlib.util.spec_from_file_location("blind_check324", CHECKER_PATH)
assert spec and spec.loader
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class BlindCheckTest(unittest.TestCase):
    def test_directory_scans_source_and_configuration_suffixes(self):
        suffixes = {
            ".java", ".py", ".ts", ".vue", ".js", ".mjs", ".cjs", ".yaml", ".yml",
            ".sql", ".properties", ".xml", ".svg", ".ps1", ".kt", ".gradle",
        }
        for suffix in sorted(suffixes):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as tmp:
                path = pathlib.Path(tmp) / ("sample" + suffix)
                path.write_text("neutral prefix\n" + _d("55+z5aSn") + "\n", encoding="utf-8")
                findings, scanned = checker.scan_paths([tmp])
                self.assertEqual(1, scanned)
                self.assertTrue(any("school-specific term" in item for item in findings), findings)

    def test_archive_members_use_the_same_source_suffix_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "selected.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("src/Example.vue", "const campus = '" + _d("5ZSQ5bKb5rm+") + "';")
                archive.writestr("ai-service/tool.py", "print('neutral')")
            findings, scanned = checker.scan_archive(path)
            self.assertEqual(2, scanned)
            self.assertTrue(any("Example.vue:1: school-specific term" in item for item in findings))

    def test_school_short_names_domains_and_locations_are_detected(self):
        samples = tuple(_d(x) for x in (
            "5Lit55+z5aSn",
            "55+z5aSn5qCh5Zut",
            "VVBDIGNhbXB1cw==",
            "6Z2S5bKb5biC",
            "6buE5bKb5Yy6",
            "bmV3cy51cGMuZWR1LmNu",
            "YXNzZXRzL3VwYy1nZW8uanNvbg==",
            "c2hvcmUtZ3VpZGU=",
        ))
        for sample in samples:
            with self.subTest(sample=sample):
                findings = checker.scan_text(sample, "sample")
                self.assertTrue(any("school-specific term" in item for item in findings), findings)

    def test_common_github_jwt_and_password_shapes_are_detected(self):
        samples = (
            "ghp_" + "A" * 24,
            "github_pat_" + "B" * 24,
            "eyJ" + "C" * 12 + "." + "D" * 12 + "." + "E" * 12,
            "password=hunter2",
            'password: "local-test-value"',
        )
        for sample in samples:
            with self.subTest(sample=sample[:16]):
                findings = checker.scan_text(sample, "sample")
                self.assertTrue(any("credential-like value" in item for item in findings), findings)

    def test_bindings_are_scoped_and_do_not_hide_other_credentials(self):
        login = "ui/src/Login.vue"
        binding = "password: pass.value }"
        self.assertEqual([], checker.scan_text(binding, login))
        self.assertTrue(checker.scan_text(binding, "other.vue"))
        for line in ("password: other.value", "password=plain.text", '@password="literal-value"',
                     binding + ", password=exposed", "password=res.value+secret"):
            with self.subTest(line=line):
                self.assertTrue(checker.scan_text(line, login))
        self.assertTrue(checker.scan_text("password=res.value+secret", "ui/src/DeviceKey.vue"))

    def test_exact_asset_paths_and_hashes_are_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root/"LICENSE").write_text("password=example", encoding="utf-8")
            for key in checker.BINARY_ASSETS:
                path = root/key
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((ROOT/key).read_bytes() + b"extra")
            (root/"copy.webp").write_bytes(next(root.rglob("*.webp")).read_bytes())
            findings, count = checker.scan_directory(root)
            self.assertEqual(len(checker.BINARY_ASSETS)+1, count)
            self.assertEqual(len(checker.BINARY_ASSETS), sum("unreviewed binary" in f for f in findings))
            self.assertTrue(any("unsupported file type" in f for f in findings))
            self.assertTrue(any("LICENSE" in f and "credential-like" in f for f in findings))

    def test_invalid_utf8_and_oversized_files_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            invalid = pathlib.Path(tmp) / "invalid.py"
            invalid.write_bytes(b"neutral\xff")
            findings = checker.scan(invalid)
            self.assertEqual([f"{invalid}: file is not valid UTF-8"], findings)

            oversized = pathlib.Path(tmp) / "oversized.py"
            oversized.write_text("neutral", encoding="utf-8")
            with mock.patch.object(checker, "MAX_FILE", 3):
                findings = checker.scan(oversized)
            self.assertEqual([f"{oversized}: file exceeds scan limit"], findings)

    def test_unsupported_directory_and_archive_members_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "asset.bin").write_bytes(b"opaque")
            findings, scanned = checker.scan_paths([tmp])
            self.assertEqual(0, scanned)
            self.assertTrue(any("unsupported file type" in item for item in findings), findings)

            archive_path = root / "selected.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("image.png", b"not a real image")
            archive_findings, count = checker.scan_archive(archive_path)
            self.assertEqual(0, count)
            self.assertTrue(any("unsupported archive member type" in item for item in archive_findings))

    def test_missing_empty_and_corrupt_inputs_never_report_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = pathlib.Path(tmp) / "empty"
            empty.mkdir()
            findings, scanned = checker.scan_paths([str(empty)])
            self.assertEqual(0, scanned)
            self.assertIn("no scanable files were found", findings)

            missing = pathlib.Path(tmp) / "missing.py"
            findings, scanned = checker.scan_paths([str(missing)])
            self.assertEqual(0, scanned)
            self.assertIn("path is missing or unreadable", findings[0])

            corrupt = pathlib.Path(tmp) / "corrupt.zip"
            corrupt.write_bytes(b"not a zip")
            findings, scanned = checker.scan_archive(corrupt)
            self.assertEqual(0, scanned)
            self.assertEqual([f"{corrupt}: unreadable archive"], findings)

    def test_cli_exit_status_and_default_selected_material(self):
        findings, scanned = checker.scan_paths(["README.blind-review.md", "competition/daily-ai"])
        self.assertEqual([], findings)
        self.assertGreaterEqual(scanned, 6)

        with tempfile.TemporaryDirectory() as tmp:
            missing = pathlib.Path(tmp) / "missing.py"
            result = subprocess.run(
                [sys.executable, "-B", str(CHECKER_PATH), str(missing)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(1, result.returncode)
            self.assertIn("path is missing or unreadable", result.stdout)
            self.assertNotIn("BLIND_REVIEW_CLEAN", result.stdout)


if __name__ == "__main__":
    unittest.main()
