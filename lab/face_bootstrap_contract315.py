from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class FaceBootstrapContract(unittest.TestCase):
    def test_pad_uses_repository_verified_fetcher(self):
        source = (ROOT / 'start-demo.ps1').read_text(encoding='utf-8-sig')
        self.assertIn('ops/fetch-pad.py', source)
        self.assertIn('PAD_SHA256', source)
        self.assertIn('FACE_AES_KEY', source)

    def test_face_weights_are_checked_after_download(self):
        source = (ROOT / 'ai-service/face.py').read_text(encoding='utf-8')
        self.assertIn('FACE_ALLOW_MODEL_DOWNLOAD', source)
        self.assertIn('official download', source)
        self.assertIn('PAD digest mismatch', source)

if __name__ == '__main__': unittest.main()
