#!/usr/bin/env python3
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import freeze

sys.path.append(str(Path(__file__).resolve().parents[2] / "holdout"))
import run_holdout


class FreezeTests(unittest.TestCase):
    def test_frozen_dataset_verifies(self) -> None:
        result = freeze.verify_frozen()
        self.assertEqual(result["counts"], {
            "sources": 6,
            "total": 40,
            "answerable": 30,
            "mustAbstain": 10,
        })

    def test_document_tamper_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            copy = Path(temporary) / "archive-copy"
            shutil.copytree(freeze.ROOT, copy)
            target = copy / "documents" / "d01.txt"
            target.write_text(target.read_text(encoding="utf-8") + "tamper\n", encoding="utf-8")
            with self.assertRaisesRegex(freeze.DatasetError, "hash changed"):
                freeze.verify_frozen(copy)

    def test_question_change_is_rejected_by_existing_freeze(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            copy = Path(temporary) / "archive-copy"
            shutil.copytree(freeze.ROOT, copy)
            target = copy / "questions40.json"
            payload = json.loads(target.read_text(encoding="utf-8"))
            payload["questions"][0]["question"] += "？"
            target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(freeze.DatasetError, "freeze mismatch"):
                freeze.verify_frozen(copy)

    def test_candidate_screen_never_sets_manual_verdict(self) -> None:
        item = {
            "type": "answerable",
            "requiredFactGroups": [["10日"], ["15日"]],
        }
        response = {
            "answer": "校内申诉10日，省级申诉15日 [1]",
            "sources": [{"ref": 1, "text": "校内10日，省级15日"}],
        }
        screening = run_holdout.candidate_screen(item, response)
        self.assertTrue(screening["lexicalScreenPass"])
        self.assertTrue(screening["citationScreenPass"])
        self.assertEqual(screening["status"], "pending-manual-review")
        self.assertIsNone(screening["semanticCorrect"])
        self.assertIsNone(screening["citationFaithful"])

    def test_candidate_screen_does_not_accept_answer_without_evidence(self) -> None:
        item = {
            "type": "answerable",
            "requiredFactGroups": [["10日"], ["15日"]],
        }
        response = {
            "answer": "校内申诉10日，省级申诉15日 [1]",
            "sources": [{"ref": 1, "text": "只有校内10日"}],
        }
        screening = run_holdout.candidate_screen(item, response)
        self.assertTrue(screening["lexicalScreenPass"])
        self.assertFalse(screening["citationScreenPass"])
        self.assertIsNone(screening["semanticCorrect"])

    def test_abstention_screen_requires_no_citation(self) -> None:
        item = {"type": "must_abstain", "requiredFactGroups": []}
        clean = run_holdout.candidate_screen(
            item, {"answer": "依据不足，无法回答。", "sources": []}
        )
        cited = run_holdout.candidate_screen(
            item, {"answer": "依据不足，无法回答 [1]", "sources": [{"ref": 1, "text": "x"}]}
        )
        self.assertTrue(clean["lexicalScreenPass"])
        self.assertFalse(cited["lexicalScreenPass"])

    def test_portable_mode_is_not_accepted_as_model_evidence(self) -> None:
        item = {
            "type": "answerable",
            "requiredFactGroups": [["10日"], ["15日"]],
        }
        response = {
            "answer": "校内申诉10日，省级申诉15日 [1]",
            "sources": [{"ref": 1, "text": "校内10日，省级15日"}],
            "protocolError": "portable-mode-detected",
        }
        screening = run_holdout.candidate_screen(item, response)
        self.assertFalse(screening["lexicalScreenPass"])
        self.assertFalse(screening["citationScreenPass"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
