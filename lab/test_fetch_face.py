from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ops"))
import importlib.util


spec = importlib.util.spec_from_file_location("fetch_face", ROOT / "ops" / "fetch-face.py")
fetch_face = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch_face)


class FetchFaceContract(unittest.TestCase):
    def test_official_archive_is_pinned_and_covers_all_extracted_models(self):
        self.assertEqual(fetch_face.ARCHIVE_SIZE, 288_621_354)
        self.assertEqual(len(fetch_face.ARCHIVE_SHA256), 64)
        self.assertEqual(set(fetch_face.MODELS), {
            "1k3d68.onnx", "2d106det.onnx", "det_10g.onnx", "genderage.onnx", "w600k_r50.onnx",
        })
        for size, expected in fetch_face.MODELS.values():
            self.assertGreater(size, 1_000_000)
            self.assertEqual(len(expected), 64)

    def test_launcher_uses_verified_assets_and_no_runtime_model_download(self):
        source = (ROOT / "start-demo.ps1").read_text(encoding="utf-8-sig")
        face = (ROOT / "ai-service" / "face.py").read_text(encoding="utf-8")
        self.assertIn("ops/fetch-face.py", source)
        self.assertIn("$env:FACE_MODELS = $runtime", source)
        self.assertNotIn("FACE_ALLOW_MODEL_DOWNLOAD", source)
        self.assertNotIn("FACE_ALLOW_MODEL_DOWNLOAD", face)
        self.assertIn("recognition weights unavailable", face)


if __name__ == "__main__":
    unittest.main()
