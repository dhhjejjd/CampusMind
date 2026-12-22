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
        self.assertIn('recognition weights unavailable', source)
        self.assertIn('PAD digest mismatch', source)
        self.assertIn('5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91', source)
        self.assertNotIn('FACE_ALLOW_MODEL_DOWNLOAD', source)

if __name__ == '__main__': unittest.main()
