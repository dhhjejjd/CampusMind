#!/usr/bin/env python3
"""Static and scoring checks for batch 318 daily-copilot materials."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class DailyCopilot318Test(unittest.TestCase):
    def test_profiles_are_switchable_and_blind_copy_is_neutral(self):
        config = json.loads((ROOT / "src/main/webapp/assets/campus-profile.json").read_text(encoding="utf-8"))
        self.assertIn("standard", config["profiles"])
        self.assertIn("blind-review", config["profiles"])
        blind = config["profiles"]["blind-review"]
        self.assertEqual("示范校园", blind["campus"])
        self.assertFalse(blind["showSchoolName"])
        self.assertFalse(blind["showSourceLinks"])
        self.assertEqual("示范体育馆", blind["venueAliases"]["体育馆"])
        import base64
        for b64_term in ("5Lit5Zu955+z5rK55aSn5a2m", "5ZSQ5bKb5rm+"):
            self.assertNotIn(base64.b64decode(b64_term).decode("utf-8"), json.dumps(blind, ensure_ascii=False))

    def test_web_home_uses_daily_copilot_and_action_cards(self):
        home = (ROOT / "ui/src/Home.vue").read_text(encoding="utf-8")
        chat = (ROOT / "ui/src/Chat.vue").read_text(encoding="utf-8")
        self.assertIn("TodayCopilot", home)
        self.assertIn("ActionCards", chat)
        self.assertIn("normalizedCards", chat)
        self.assertIn("今日副驾驶", (ROOT / "ui/src/TodayCopilot.vue").read_text(encoding="utf-8"))
        self.assertIn("requiresConfirmation", (ROOT / "ui/src/actionCards.ts").read_text(encoding="utf-8"))

    def test_android_has_profile_assets_and_quick_bubbles(self):
        main = (ROOT / "android/src/Main.java").read_text(encoding="utf-8")
        self.assertIn("CampusProfile.load(this)", main)
        self.assertIn("todayBubbles", main)
        self.assertIn("今日副驾驶", main)
        for name in ("standard", "blind-review", "competition-demo"):
            self.assertTrue((ROOT / "android/assets/profiles" / f"{name}.json").is_file())

    def test_eval_dataset_has_exactly_thirty_questions(self):
        data = json.loads((ROOT / "competition/daily-ai/questions30.json").read_text(encoding="utf-8"))
        rows = data["questions"]
        self.assertEqual(30, len(rows))
        self.assertEqual(30, len({row["id"] for row in rows}))
        self.assertGreaterEqual(sum(bool(row["must_abstain"]) for row in rows), 6)
        self.assertTrue(all(isinstance(row["question"], str) and row["question"].strip() for row in rows))

    def test_eval_self_test_is_explicit_and_not_a_live_claim(self):
        proc = subprocess.run(
            [sys.executable, "-B", str(ROOT / "competition/daily-ai/eval_rag_graphrag.py"), "--self-test"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        result = json.loads(proc.stdout)
        self.assertEqual("self-test-only", result["kind"])
        self.assertEqual(30, result["summary"]["n"])
        self.assertEqual(1.0, result["summary"]["accuracy"])
        self.assertEqual(1.0, result["summary"]["citation_traceability"])
        self.assertEqual(1.0, result["summary"]["abstention_correctness"])


if __name__ == "__main__":
    unittest.main()
