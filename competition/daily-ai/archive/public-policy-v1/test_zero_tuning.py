import argparse
import ast
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import freeze
import verify_holdout

ROOT = Path(__file__).resolve().parent
DAILY = ROOT.parents[1]
sys.path.append(str(DAILY / "holdout"))
import run_holdout

class ZeroTuningTest(unittest.TestCase):
    def test_legacy_runner_is_not_replayed(self):
        source=(ROOT/"run_deepseek_zero_tuning.py").read_text(encoding="utf8")
        self.assertNotIn('item["sourceIds"]', source)
        self.assertIn("Historical receipt only", source)
        self.assertIn("competition/daily-ai/archive/natural-v1/run_holdout.py", source)

    def test_archived_module_references_are_not_a_second_active_holdout(self):
        # The corrected replication shares the immutable archive. No cloned corpus or labels.
        rerun = DAILY / "holdout"
        for name in ("corpus", "documents", "freeze.json", "questions40.json"):
            self.assertFalse((rerun / name).exists(), "duplicate holdout data")
        self.assertTrue((rerun / "run_holdout.py").is_file())
        self.assertEqual(sorted(p.name for p in DAILY.iterdir()
                                if p.name.casefold().startswith("holdout") and (p.is_dir() or p.is_symlink())),
                         ["holdout"])
        self.assertFalse(rerun.is_symlink())
        current=(ROOT.parent/"natural-v1"/"run_holdout.py").read_text(encoding="utf8")
        tree=ast.parse(current)
        source=ast.unparse(tree)
        self.assertNotIn('item["sourceIds"]', source)
        self.assertIn("graph_rag.parse_triples", current)
        self.assertIn("graph_rag.rank_edges", current)

    def test_receipt_declares_scope(self):
        data=json.loads((ROOT/"receipt.json").read_text(encoding="utf8"))
        self.assertEqual(data["service"]["retrievalPolicy"],"all six frozen documents; no question sourceIds used")
        self.assertEqual(len(data["rows"]),80)
        self.assertNotIn("zhixing-campus", json.dumps(data,ensure_ascii=False))

class ReceiptAuditTests(unittest.TestCase):
    def test_archive_integrity_does_not_establish_gain(self):
        report = verify_holdout.verify()
        self.assertEqual(report["status"], "ARCHIVED_INVALID_CONTROL")
        self.assertFalse(report["control"]["validForComparativeGain"])
        self.assertIsNone(report["multiHopNetDeltaGraphMinusRag"])
        self.assertIsNone(report["semanticAccuracy"])
        self.assertEqual(report["control"]["sameFirstSixPairs"], 40)
        self.assertEqual(report["control"]["evidencePerArm"], {"rag": 6, "graphrag": 8})
        self.assertEqual((report["inputTokens"], report["outputTokens"]), (41056, 3708))
        self.assertEqual(report["estimatedCostCny"], 0.111776)
        self.assertEqual(report["p95LatencyMs"], 961.81)
        for arm, expected in (("rag", 36), ("graphrag", 34)):
            self.assertEqual(report["historicalLexicalScreen"][arm]["correct"], expected)
            self.assertEqual(report["historicalLexicalScreen"][arm]["abstain"], 10)
        strict = subprocess.run([sys.executable, "-B", "-O", str(ROOT / "verify_holdout.py"),
                                 "--require-valid"], capture_output=True)
        self.assertNotEqual(strict.returncode, 0)
        self.assertIn(b"ineligible", strict.stderr)

    def test_archive_rejects_relabeling_and_recomputed_bad_rows(self):
        original = json.loads((ROOT / "receipt.json").read_bytes())
        questions = {q["id"]: q for q in json.loads((ROOT / "questions40.json").read_bytes())["questions"]}
        corpus = {line.strip() for doc in (ROOT / "documents").glob("*.txt")
                  for line in doc.read_text(encoding="utf8").splitlines()}
        with tempfile.TemporaryDirectory() as folder:
            data = copy.deepcopy(original)
            data["service"]["retrievalPolicy"] = "production verified"
            (Path(folder) / "receipt.json").write_text(json.dumps(data), encoding="utf8")
            with patch.object(verify_holdout.freeze, "verify_frozen", return_value={}), \
                    self.assertRaisesRegex(ValueError, "receipt hash"):
                verify_holdout.verify(Path(folder))

        for field in ("duplicate", "evidence", "label", "cost", "tokens", "nan", "bool", "range", "inline"):
            data = copy.deepcopy(original)
            row = data["rows"][0]
            if field == "duplicate":
                data["rows"][1] = row
            elif field == "evidence":
                row["evidence"][0] = "not in corpus"
            elif field == "label":
                row["screening"]["factGroupsMentioned"] = False
            elif field == "cost":
                data["summary"]["estimatedCostCny"] = 1
            elif field == "tokens":
                row["usage"]["prompt_tokens"] += 1
            elif field == "nan":
                row["latencyMs"] = float("nan")
            else:
                row["response"]["citations"] = {"bool": [True, 2], "range": [7], "inline": [1]}[field]
                row["responseSha256"] = hashlib.sha256(
                    json.dumps(row["response"], ensure_ascii=False, sort_keys=True).encode()
                ).hexdigest()
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_holdout.audit_rows(data, questions, corpus)


class ServiceProtocolTests(unittest.TestCase):
    def test_six_uploads_then_alternating_http_pairs_without_gold_labels(self):
        # Exercise the real client and payload builder. No network, no paid requests.
        questions = json.loads((ROOT / "questions40.json").read_bytes())["questions"]
        events = []
        index = []
        manifest = freeze.verify_frozen()
        documents = {p.name: p.read_bytes() for p in (ROOT / "documents").glob("*.txt")}

        def fake_http(url, token, *, method="GET", payload=None, raw_body=None, timeout=1):
            if method == "PUT":
                index.append(dict(id=url.split("?")[0].split("/")[-1], version=1, state="ready", portable=False))
                events.append(("upload", hashlib.sha256(raw_body).hexdigest()))
                return {}
            if method == "GET":
                return {"state": "ready", "version": 1}
            self.assertTrue(url.endswith("/ask"))
            self.assertEqual(method, "POST")
            events.append(("ask", payload))
            return {"answer": verify_holdout.ABSTAIN, "sources": [], "abstained": True}

        with tempfile.TemporaryDirectory() as folder, \
                patch.dict(os.environ, {"TEST_SERVICE_TOKEN": "private-fixture"}), \
                patch.object(run_holdout, "list_documents", side_effect=lambda *args: list(index)), \
                patch.object(run_holdout, "_request_json", side_effect=fake_http):
            args = argparse.Namespace(base_url="http://localhost", uid="demo", scope="test",
                                      model="fixture", token_env="TEST_SERVICE_TOKEN",
                                      output=Path(folder) / "result.json", pace_seconds=0,
                                      timeout=1, index_timeout=1)
            result = run_holdout.collect(args, manifest, documents, questions)
            self.assertNotIn("private-fixture", json.dumps(result))
            self.assertIsNone(result["summary"]["accuracy"])
            self.assertEqual({digest for kind, digest in events[:6] if kind == "upload"},
                             set(freeze.verify_frozen()["documents"].values()))
            self.assertEqual(events[6:], [
                ("ask", {"question": q["question"], "mode": mode})
                for i, q in enumerate(questions)
                for mode in (("hybrid", "rag") if i % 2 else ("rag", "hybrid"))
            ])
            with self.assertRaisesRegex(ValueError, "already exist"):
                run_holdout.collect(args, manifest, documents, questions)
            self.assertEqual(len(events), 86)

    def test_a_refusal_returning_private_excerpts_cannot_pass(self):
        q = {"type": "must_abstain", "requiredFactGroups": []}
        for sources in ([{"ref": 1, "text": "synthetic"}], None, "invalid"):
            result = run_holdout.candidate_screen(q, {"answer": verify_holdout.ABSTAIN, "sources": sources})
            self.assertFalse(result["lexicalScreenPass"])
            self.assertFalse(result["citationScreenPass"])


if __name__ == "__main__":
    unittest.main()
