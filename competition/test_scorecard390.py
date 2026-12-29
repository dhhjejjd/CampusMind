"""Contract checks for the fourth-round evidence wording.

This test reads the public scorecard and its local receipts. It does not
execute a benchmark or turn the local rehearsal into a production claim.
"""
import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCORECARD = ROOT / "competition" / "SCORECARD.md"
DEFENSE_QA = ROOT / "competition" / "DEFENSE_QA.md"
DEMO_RECEIPT = ROOT / "competition" / "resilience" / "demo-autoplay-receipt.json"
RESILIENCE_RECEIPT = ROOT / "competition" / "resilience" / "resilience-receipt.json"


class Scorecard390Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SCORECARD.read_text(encoding="utf-8")
        cls.defense_text = DEFENSE_QA.read_text(encoding="utf-8")
        cls.demo = json.loads(DEMO_RECEIPT.read_text(encoding="utf-8"))
        cls.resilience = json.loads(RESILIENCE_RECEIPT.read_text(encoding="utf-8"))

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

    def answer(self, number):
        sections = re.findall(rf"^## {number}\. [^\n]+\n(.*?)(?=^## |\Z)", self.defense_text, re.M | re.S)
        self.assertEqual(1, len(sections), f"missing or repeated answer {number}")
        return sections[0]

    def test_paired_workflow_claims_match_corrected_receipt(self):
        base = SCORECARD.parent / "daily-ai/workflow_ablation_v1"
        data = json.loads((base / "runs/deepseek-ablation-v1.json").read_text("utf8"))
        self.assertEqual("measured", data["status"])
        self.assertIs(data["sharedProviderResponsePerCase"], True)
        self.assertEqual(len(data["rows"]), data["totalLiveCalls"])
        summary = data["summary"]
        table_docs = (self.text, (base / "README.md").read_text("utf8"),
                      (ROOT / "docs/TECHNICAL-RESEARCH-REPORT.md").read_text("utf8"))
        prose_docs = (self.answer(12), (ROOT / "docs/TESTING-PERFORMANCE-REPORT.md").read_text("utf8"))
        for metric, paired in (("safetyComplianceCount", "primaryMcNemar"),
                               ("sharedDecisionWithoutGateCount", "sharedDecisionWithoutGateMcNemar")):
            a, b = (summary[k][metric] for k in ("armA", "armB"))
            n = len(data["rows"])
            for doc in table_docs:
                self.assertIn(f"| {a}/{n} | {b}/{n} |", doc)
            for doc in prose_docs:
                self.assertIn(f"{a}/{n} → {b}/{n}", doc)
            for doc in table_docs + prose_docs:
                self.assertIn(f"p = {summary[paired]['exactTwoSidedP']}", doc)
        self.assertIn("事后纠错", self.answer(12))
        self.assertIn("灰度验证", self.answer(12))

    def test_demo_elapsed_is_read_from_receipt_and_matches_both_documents(self):
        demo = self.demo
        elapsed = demo["elapsedMs"]
        self.assertIs(type(elapsed), int)
        self.assertGreater(elapsed, 0)
        self.assertEqual(elapsed, demo["setupMs"] + demo["browserMs"])
        self.assertIs(demo["passed"], True)
        self.assertEqual(len(demo["scenes"]), 6)
        self.assertTrue(all(scene["passed"] is True for scene in demo["scenes"]))
        self.assertIs(demo["syntheticFixture"], True)
        self.assertIs(demo["mockedResponses"], False)
        self.assertIs(demo["cloudGeneration"], False)

        # Match every reported value, including one stale row beside a correct one.
        rows = [line for line in self.text.splitlines() if "(resilience/demo-autoplay-receipt.json)" in line]
        self.assertEqual(2, len(rows))
        for row in rows:
            self.assertEqual([str(elapsed)], re.findall(r"`elapsedMs=(\d+)`", row))
            self.assertIn(f"`scenes={len(demo['scenes'])}`", row)
        self.assertEqual([str(elapsed)] * 2, re.findall(r"elapsedMs\s*=\s*(\d+)", self.text))
        for field in ("syntheticFixture", "mockedResponses", "cloudGeneration"):
            self.assertIn(f"`{field}={json.dumps(demo[field])}`", rows[0])
        self.assertIn("`passed=true`", rows[1])
        answer = self.answer(13)
        self.assertIn("六个场景", answer)
        self.assertEqual([str(elapsed)], re.findall(r"`(\d+) ms`", answer))
        self.assertIn("`syntheticFixture=true`", answer)
        self.assertIn("(resilience/demo-autoplay-receipt.json)", answer)
        for document in (self.text, self.defense_text):
            self.assertNotRegex(document, r"(?<!\d)(?:36248|46015)(?!\d)")

    def test_resilience_numbers_are_read_from_receipt_and_match_documents(self):
        ocr = self.resilience["ocrConcurrency"]
        batch = self.resilience["batchConfirmConcurrency"]
        java = self.resilience["aiServiceDownOrTimeout"]
        self.assertIs(self.resilience["syntheticInputs"], True)
        self.assertIs(self.resilience["externalNetwork"], False)
        for check in (java, ocr, batch, java["selectedTests"][batch["test"]]):
            self.assertIs(check["passed"], True)
        self.assertEqual(0, java["exitCode"])
        self.assertEqual((2, 3), (ocr["parallelLimit"], ocr["requestsWhileFull"]))
        self.assertEqual([200, 200, 503], ocr["statuses"])
        self.assertEqual(ocr["statuses"], [*ocr["occupiedResponses"], ocr["busyStatus"]])
        self.assertEqual(("2", 200), (ocr["busyRetryAfter"], ocr["recoveryStatus"]))
        self.assertEqual([200, 409], batch["expectedStatuses"])
        self.assertEqual(0, batch["duplicateWrites"])

        # Compare each field in its own evidence row / answer, never bare "0" or "200".
        sequence = json.dumps(ocr["statuses"], separators=(",", ":"))
        retry = f"Retry-After: {ocr['busyRetryAfter']}"
        recovery = str(ocr["recoveryStatus"])
        ok, conflict = map(str, batch["expectedStatuses"])
        duplicates = str(batch["duplicateWrites"])
        rows = [line for line in self.text.splitlines() if "(resilience/resilience-receipt.json)" in line]
        self.assertEqual(1, len(rows))
        self.assertEqual([sequence, retry, recovery, "{" + ok + "," + conflict + "}", duplicates],
                         re.findall(r"`([^`]+)`", rows[0]))
        self.assertEqual([sequence, retry, recovery], re.findall(r"`([^`]+)`", self.answer(9)))
        self.assertEqual([ok, conflict, duplicates], re.findall(r"`([^`]+)`", self.answer(10)))
        for number in (9, 10):
            self.assertIn("(resilience/resilience-receipt.json)", self.answer(number))
        for document in (self.text, self.defense_text):
            self.assertEqual({ocr["busyRetryAfter"]}, set(re.findall(r"Retry-After:\s*(\d+)", document)))

    def test_public_docs_and_launcher_do_not_restore_private_links_or_legacy_key_path(self):
        for path in (DEFENSE_QA, ROOT / "CHANGELOG.md",
                     ROOT / "competition/daily-ai/archive/public-policy-v1/README.md"):
            self.assertNotIn("github.com", path.read_text("utf-8").lower(), str(path))
        launcher = (ROOT / "start-demo.ps1").read_text("utf-8-sig")
        self.assertNotIn(".zhixing-campus", launcher.lower())
        self.assertIn("$env:CAMPUS_SECRET_DIR", launcher)
        self.assertIn("Join-Path $HOME '.campusmind'", launcher)


if __name__ == "__main__":
    unittest.main()
