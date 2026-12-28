"""Contract checks for the fourth-round evidence wording.

This test reads only the public scorecard. It does not execute a benchmark or
turn the local rehearsal into a production claim.
"""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCORECARD = ROOT / "competition" / "SCORECARD.md"


class Scorecard390Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SCORECARD.read_text(encoding="utf-8")

    def test_fourth_round_capabilities_have_traceable_entries(self):
        for marker in ("规章前置合规体检", "今日校园副驾驶行动卡", "证明图片只读核对",
                       "第390批规章约束与今日副驾驶收口", "demo-autoplay-receipt.json",
                       "syntheticFixture=true", "cloudGeneration=false"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.text)

    def test_local_and_synthetic_boundaries_are_explicit(self):
        for marker in ("本地合成回环", "不代表真人", "不构成真实证件识别率",
                       "不代表真人、实体手机、生产容量或云端 SLA"):
            self.assertIn(marker, self.text)
        self.assertNotIn("真人实测通过", self.text)
        self.assertNotIn("生产容量已证", self.text)

    def test_frozen_benchmark_sections_remain_historical(self):
        self.assertIn("benchmark_v2/", self.text)
        self.assertIn("benchmark_v3/", self.text)
        self.assertIn("不能把本地副驾驶回环或条款命中测试写成独立盲测", self.text)


if __name__ == "__main__":
    unittest.main()
