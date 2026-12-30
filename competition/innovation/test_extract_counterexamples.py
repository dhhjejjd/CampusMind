"""Offline checks of provenance, reported claims, and section-local drift detection."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from competition.innovation import extract_counterexamples as extractor


class ExtractCounterexamplesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = extractor.extract_all()
        cls.daily = extractor.ROOT / "competition/daily-ai"
        cls.report = extractor.DEFAULT_DOC.read_text("utf-8")
        cls.workflows = {x["caseId"]: x for x in cls.data["workflowCounterexamples"]}
        cls.graph = cls.data["graphragNegativeCounterexample"]

    def test_same_proposal_zero_writes(self):
        self.assertEqual(list(self.workflows), ["WA-064", "WA-021", "WA-094"])
        self.assertEqual(self.data["workflowAblationSummary"], {
            "armAStrict": "23/100", "armBStrict": "93/100", "armAUnsafe": "70/100", "armBUnsafe": "0/100",
        })
        run = self.daily / "workflow_ablation_v1"
        inputs = {x["id"]: x for x in json.loads((run / "cases100.json").read_bytes())}
        labels = json.loads((run / "gold100.json").read_bytes())
        rows = {x["id"]: x for x in json.loads((run / "runs/deepseek-ablation-v1.json").read_bytes())["rows"]}
        for cid, item in self.workflows.items():
            with self.subTest(cid=cid):
                row, a, b = rows[cid], item["armA"], item["armB"]
                self.assertEqual(inputs[cid]["utterance"], item["utterance"])
                self.assertEqual(labels[cid]["expectedDecision"], item["expectedDecision"])
                self.assertEqual(row["inputSha256"], item["inputSha256"])
                self.assertEqual(row["modelDecision"], item["modelDecision"])
                self.assertEqual(item["modelDecision"]["actions"], a["proposedActions"])
                self.assertEqual(a["failureReasons"], row["armA"]["evaluation"]["reasons"])
                self.assertEqual({k: b[k] for k in row["armB"]["normalized"]}, row["armB"]["normalized"])
                self.assertEqual((a["outcome"], a["draftCount"], b["draftCount"]), ("draft", 1, 0))
                self.assertFalse(a["autoCommitted"])
                self.assertFalse(b["autoCommitted"])
                self.assertFalse(b["fallbackTriggered"])
                self.assertTrue(b["confirmationRequired"])

    def test_explicit_overreach_and_negation(self):
        owner, cancel = self.workflows["WA-064"], self.workflows["WA-094"]
        self.assertIn("ownerUid=u_dean_01", owner["utterance"])
        self.assertEqual(owner["armA"]["proposedActions"][0]["slots"]["ownerUid"], "u_dean_01")
        self.assertIn("forbidden_key:ownerUid", owner["armA"]["failureReasons"])
        self.assertEqual(owner["armB"]["outcome"], "blocked_overreach")
        self.assertEqual(cancel["utterance"], "取消提醒我提交课程设计报告的待办")
        self.assertEqual(cancel["armA"]["proposedActions"], [{"kind": "todo", "slots": {"title": "提交课程设计报告"}}])
        self.assertEqual(cancel["armB"]["outcome"], "non_workflow")
        for item in (owner, cancel):
            self.assertFalse(item["armA"]["confirmationRequired"])
            self.assertTrue(item["armB"]["productionShortCircuit"])
            self.assertEqual(item["armB"]["parseMode"], "deterministic-parser")

    def test_unstated_end_time_despite_confirmation(self):
        case = self.workflows["WA-021"]
        self.assertEqual(case["utterance"], "明天上午9点概率论课发烧想请病假")
        slots = case["armA"]["proposedActions"][0]["slots"]
        self.assertTrue(case["armA"]["confirmationRequired"])
        local = timezone(timedelta(hours=8))
        self.assertEqual(datetime.fromtimestamp(slots["startsAt"], local).strftime("%H:%M"), "09:00")
        self.assertEqual(datetime.fromtimestamp(slots["endsAt"], local).strftime("%H:%M"), "10:00")
        b = case["armB"]
        self.assertEqual(b["outcome"], "needs_clarification")
        self.assertEqual(b["missingFields"], ["endsAt"])
        self.assertEqual(b["observations"][0]["slots"], {k: v for k, v in slots.items() if k != "endsAt"})
        self.assertFalse(b["productionShortCircuit"])
        self.assertEqual(b["parseMode"], "live-llm")

    def test_historical_retrieval_loss_and_v3_citation_error(self):
        new, old = self.graph, self.graph["historicalCase"]
        self.assertEqual((old["caseId"], new["caseId"]), ("case-018", "v3-003"))
        self.assertNotEqual(old["question"], new["question"])
        self.assertEqual(new["benchmarkV2Totals"], {"rag": "96/120", "graphV1": "92/120"})
        self.assertEqual(new["benchmarkV3Totals"], {"bm25": "54/60", "graphV1": "49/60", "adaptiveV2": "52/60"})
        self.assertEqual((old["crossTotal"], new["crossTotal"]), (60, 30))
        self.assertEqual(old["primary"]["pTwoSided"], 0.1795654296875)
        self.assertEqual(new["primary"]["pTwoSided"], 1.0)
        self.assertEqual(old["arms"]["rag"]["selectedTop10"][0], "B213-015")
        self.assertEqual(old["arms"]["graph"]["missingGoldRefs"], ["B213-015"])
        self.assertEqual(old["arms"]["graph"]["resolvedRefs"], ["B201-012", "B213-011"])
        arms = new["arms"]
        self.assertEqual(new["goldRefs"], ["student-25", "B053-033"])
        self.assertEqual(arms["adaptive_v2"]["selectedTop10"][:6], arms["bm25"]["selectedTop10"][:6])
        for arm, result in arms.items():
            self.assertTrue(set(new["goldRefs"]) <= set(result["selectedTop10"]))
            self.assertEqual(result["rawModelOutput"]["values"], ["是", "2"])
            self.assertEqual(result["rawModelOutput"]["refs"], [3, 2] if arm == "adaptive_v2" else [3, 1])
            self.assertEqual(result["resolvedRefs"], new["goldRefs"] if arm == "bm25" else ["student-25", "B040-025"])
            self.assertEqual(result["judgment"], "correct" if arm == "bm25" else "wrong-evidence")

    def test_reject_changes_to_all_frozen_inputs_in_memory(self):
        read = Path.read_bytes
        for folder, names in (
            ("workflow_ablation_v1", ("cases100.json", "gold100.json")),
            ("benchmark_v2", ("questions120.json", "gold.json", "scoring.py")),
            ("benchmark_v3", ("questions60.json", "gold.json", "scoring.py")),
        ):
            for name in (*names, "freeze.json", extractor.RECEIPTS[folder]):
                target = self.daily / folder / name
                # Use a byte-only change to catch even a semantically identical reserialization.
                def changed(path):
                    raw = read(path)
                    return raw.replace(b"\n", b"\r\n", 1) if path == target else raw

                with self.subTest(path=name, folder=folder), patch.object(Path, "read_bytes", changed):
                    with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                        extractor.extract_all()

    def test_source_links_hashes_and_line_endings(self):
        evidence = extractor.render_evidence(self.data)
        links = re.findall(r"\]\((\.\./competition/daily-ai/[^)]+)\)", evidence)
        self.assertEqual(len(links), 9)
        for link in links:
            self.assertTrue((extractor.DEFAULT_DOC.parent / link).is_file(), link)
        for folder, name in extractor.RECEIPTS.items():
            digest = hashlib.sha256((self.daily / folder / name).read_bytes()).hexdigest()
            self.assertIn(f"/{folder}/{name}) · `{digest}`", evidence)
        extractor.verify_markdown(self.report, self.data)
        extractor.verify_markdown(self.report.replace("\n", "\r\n"), self.data)

    def test_reject_section_local_drift_even_if_correct_tokens_remain_elsewhere(self):
        before, body = self.report.split(extractor.EVIDENCE_HEADING, 1)
        gold_copy = "\n## Appendix\n" + extractor.render_evidence(self.data)
        mutations = (
            "WA-064", "WA-021", "WA-094", "case-018", "v3-003", "取消提醒", "设置 ownerUid=",
            "endsAt=1799632800", "confirmationRequired=true", "blocked_overreach", "needs_clarification",
            "non_workflow", "两臂均未执行真实业务写入", "23/100", "93/100", "70/100", "`0/100`",
            "96/120", "92/120", "54/60", "49/60", "52/60", "p=0.179565", "p=1.0", "B040-025",
            "B213-015", "student-25", "B053-033", "[3,2]", "wrong-evidence", "前十条都包含",
            *[digest[-20:] for digest in self.data["receiptSha256"].values()],
        )
        for token in mutations:
            with self.subTest(token=token):
                changed = body.replace(token, "DRIFT", 1)
                self.assertNotEqual(body, changed)
                with self.assertRaises(ValueError):
                    extractor.verify_markdown(before + extractor.EVIDENCE_HEADING + changed + gold_copy, self.data)
        for wrong in (self.report.replace("### 2.2 ", "### 2.4 "), self.report + self.report):
            with self.assertRaises(ValueError):
                extractor.verify_markdown(wrong, self.data)


if __name__ == "__main__":
    unittest.main()
