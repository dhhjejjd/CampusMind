import ast
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class NaturalPolicyHoldoutTests(unittest.TestCase):
    def test_frozen_shape_and_hashes(self):
        freeze = json.loads((ROOT / "freeze.json").read_text(encoding="utf-8"))
        questions = json.loads(
            (ROOT / "questions40.json").read_text(encoding="utf-8")
        )["questions"]
        self.assertEqual(freeze["counts"], {
            "corpus": 6,
            "total": 40,
            "singleDocumentFact": 15,
            "multiHop": 15,
            "mustAbstain": 10,
        })
        self.assertEqual(len(questions), 40)
        self.assertEqual(
            sum(q["category"] == "single_document_fact" for q in questions), 15
        )
        self.assertEqual(sum(q["category"] == "multi_hop" for q in questions), 15)
        self.assertEqual(sum(q["type"] == "must_abstain" for q in questions), 10)

    def test_runner_has_no_oracle_filter_or_neighbor_graph(self):
        source = (ROOT / "run_holdout.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        normalized = ast.unparse(tree)
        self.assertNotIn("sourceIds", normalized)
        self.assertIn("graph_rag.parse_triples", source)
        self.assertIn("graph_rag.rank_edges", source)
        self.assertNotIn("line - 1", normalized)
        self.assertNotIn("line + 1", normalized)

    def test_service_runner_uses_upload_index_and_two_service_modes(self):
        source = (ROOT / "run_service_holdout.py").read_text(encoding="utf-8")
        self.assertIn("/documents/", source)
        self.assertIn("/ask", source)
        self.assertIn('"rag"', source)
        self.assertIn('"hybrid"', source)
        self.assertNotIn("sourceIds", source)

    def test_receipt_replays_offline_verifier(self):
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "verify_holdout.py")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"status": "ARCHIVED_INVALID_CONTROL"', result.stdout)
        self.assertIn('"validForComparativeGain": false', result.stdout)
        self.assertIn('"samePromptShaPairs": 40', result.stdout)
        self.assertIn('"multiHopNetDeltaGraphMinusRag": null', result.stdout)
        self.assertIn('"verifiability": "incomplete"', result.stdout)
        self.assertIn('"promptShaDefinition": "sha256(canonical JSON of the complete request payload', result.stdout)

    def test_invalid_comparison_cannot_be_used_as_gain(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ROOT / "verify_holdout.py"),
                "--require-valid",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("invalid comparative control", result.stderr + result.stdout)

    def test_strict_mode_rejects_distinct_but_incomplete_evidence(self):
        receipt = json.loads((ROOT / "receipt.json").read_text(encoding="utf-8"))
        # Make every pair distinguishable without fabricating a successful
        # answer. The strict gate must still reject the archive as incomplete.
        for item in receipt["rows"]:
            if item["arm"] == "graph":
                item["promptSha"] = (item["id"] + "-distinct").encode().hex().ljust(64, "0")[:64]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "incomplete.json"
            path.write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "verify_holdout.py"),
                    "--receipt",
                    str(path),
                    "--require-valid",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("incomplete evidence", result.stderr + result.stdout)

    def test_wrong_stored_answer_is_not_counted_as_correct(self):
        receipt = json.loads((ROOT / "receipt.json").read_text(encoding="utf-8"))
        row = next(item for item in receipt["rows"] if item.get("answer") and not item.get("error"))
        row["answer"] = "伪造的无依据结论 [1]"
        row["cited"] = [1]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wrong-answer.json"
            path.write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "verify_holdout.py"), "--receipt", str(path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertGreaterEqual(report["metrics"][row["arm"]]["unverifiableRows"], 1)

    def test_expected_check_is_not_a_source_of_truth(self):
        receipt = json.loads((ROOT / "receipt.json").read_text(encoding="utf-8"))
        receipt["rows"][0]["expectedCheck"] = True
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tampered.json"
            path.write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "verify_holdout.py"), "--receipt", str(path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"receiptExpectedCheckIgnored": true', result.stdout)

    def test_mutated_receipt_is_rejected(self):
        receipt = json.loads((ROOT / "receipt.json").read_text(encoding="utf-8"))
        receipt["rows"] = receipt["rows"][:-1]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "verify_holdout.py"),
                    "--receipt",
                    str(path),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("paired row count", result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()
