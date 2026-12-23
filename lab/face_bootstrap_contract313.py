from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class FaceBootstrapContract(unittest.TestCase):
    def test_one_click_enables_face_dependency_profile(self):
        launcher = (ROOT / 'CampusMind-一键启动.cmd').read_text(encoding='ascii')
        startup = (ROOT / 'start-campus.ps1').read_text(encoding='utf-8-sig')
        demo = (ROOT / 'start-demo.ps1').read_text(encoding='utf-8-sig')
        self.assertIn('CAMPUS_ENABLE_FACE=1', launcher)
        self.assertIn('CAMPUS_ENABLE_FACE', startup)
        self.assertIn("CAMPUS_FULL_AI", demo)
        self.assertIn("ops/fetch-pad.py", demo)
        self.assertIn("ops/fetch-face.py", demo)
        self.assertIn("Face models are not prepared in the fast launcher path", demo)

    def test_full_profile_does_not_bypass_model_checks(self):
        face = (ROOT / 'ai-service/face.py').read_text(encoding='utf-8')
        self.assertIn('recognition weights unavailable', face)
        self.assertIn('PAD digest mismatch', face)

if __name__ == '__main__': unittest.main()
