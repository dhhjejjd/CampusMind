from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tts


class TtsIntegrityTests(unittest.TestCase):
    def test_missing_digest_refuses_remote_model_by_default(self):
        with patch.dict(os.environ, {"TTS_REQUIRE_SHA256": "1", "TTS_MODEL_SHA256": "", "TTS_CONFIG_SHA256": ""}, clear=False):
            with self.assertRaisesRegex(RuntimeError, "TTS_MODEL_SHA256"):
                tts._expected_sha256("model")

    def test_digest_is_validated_for_cached_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "voice.onnx"
            path.write_bytes(b"trusted voice bytes")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            tts._verify(path, digest, "model")
            self.assertTrue(path.exists())

    def test_mismatch_removes_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "voice.onnx"
            path.write_bytes(b"tampered voice bytes")
            with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch"):
                tts._verify(path, "0" * 64, "model")
            self.assertFalse(path.exists())

    def test_development_override_is_explicit(self):
        with patch.dict(os.environ, {"TTS_REQUIRE_SHA256": "0"}, clear=False):
            self.assertIsNone(tts._expected_sha256("config"))


if __name__ == "__main__":
    unittest.main()
