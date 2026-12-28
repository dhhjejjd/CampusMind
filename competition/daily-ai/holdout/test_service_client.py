"""Exercise the production HTTP client with synthetic, in-memory transport fixtures."""
import argparse
import copy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

import run_holdout as client

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT.parent / "archive"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_bytes(json.dumps(value, ensure_ascii=False).encode())
    return digest(path.read_bytes())


class ServiceClientTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        folder = self.root / "corpus"
        folder.mkdir()
        self.corpus = {}
        for i in range(6):
            name = f"policy{i}.md"
            data = f"## 制度 {i}\n申请须预留三天。".encode()
            (folder / name).write_bytes(data)
            self.corpus[name] = digest(data)
        self.questions = [
            {"id": f"q{i}", "question": f"事项 {i} 的办理期限？", "sourceIds": ["policy1"],
             "type": "answerable" if i < 30 else "must_abstain",
             "category": "single_document_fact" if i < 15 else "multi_hop" if i < 30 else "must_abstain",
             "requiredFactGroups": [["三天"]] if i < 30 else []}
            for i in range(40)
        ]
        self.args = argparse.Namespace(dataset=self.root, scope="policy", uid="synthetic",
            token_env="HOLDOUT_TEST_TOKEN", model="test-only", timeout=2, index_timeout=2,
            base_url="http://127.0.0.1:1", pace_seconds=0, output=self.root / "result.json")
        self.enterContext(patch.dict(os.environ, {self.args.token_env: "test-only-private-value"}))
        self.events = []
        self.index = []
        self.enterContext(patch.object(client, "_read", side_effect=self.transport))
        self.freeze()

    def freeze(self):
        qhash = write_json(self.root / "questions40.json", {"datasetId": "synthetic", "questions": self.questions})
        self.args.manifest_sha256 = write_json(self.root / "freeze.json", {
            "schemaVersion": 1, "datasetId": "synthetic", "corpus": self.corpus,
            "questionsSha256": qhash, "frozenAt": "2026-01-01T00:00:00Z"})

    def transport(self, request, timeout, token):
        method = request.get_method()
        self.assertEqual(request.get_header("Authorization"), "Bearer test-only-private-value")
        path = request.selector
        self.events.append((method, path, request.data))
        if method == "PUT":
            self.assertIn("expectedVersion=0", path)
            doc = path.split("?")[0].split("/")[-1]
            self.index.append(dict(id=doc, scope="policy", state="ready", version=1, portable=False))
            return {"document": doc, "version": 1}
        if method == "GET":
            if path.endswith("/documents"):
                return self.index.copy()
            return {"state": "ready", "version": 1}
        self.assertEqual((method, path), ("POST", "/users/synthetic/scopes/policy/ask"))
        self.assertEqual(len(self.index), 6)
        item = json.loads(request.data)
        self.assertEqual(set(item), {"question", "mode"})
        if int(item["question"].split()[1]) >= 30:
            return {"answer": "依据不足，无法回答。", "sources": [], "abstained": True}
        return {"answer": "须预留三天[1]。", "sources": [
            dict(document=self.index[0]["id"], ref=1, chunk="c1", version=1, text="申请须预留三天。")
        ], "debug": "must-not-be-stored"}

    def test_poisoned_gold_changes_only_postprocessing_and_never_transport(self):
        first = client.run(self.args)
        self.assertEqual(first["summary"]["citationScreenPasses"], 80)
        self.assertIsNone(first["summary"]["accuracy"])
        self.assertNotIn("must-not-be-stored", self.args.output.read_text(encoding="utf8"))
        self.assertNotIn("test-only-private-value", self.args.output.read_text(encoding="utf8"))
        expected = self.events.copy()
        self.assertEqual([json.loads(raw) for m, _, raw in expected if m == "POST"], [
            {"question": q["question"], "mode": mode} for i, q in enumerate(self.questions)
            for mode in (("rag", "hybrid") if i % 2 == 0 else ("hybrid", "rag"))])
        for row in self.questions:
            row["id"] += "-different"
            row["sourceIds"] = ["unrelated"]
            row["expectedSourceLocators"] = ["never-send"]
            if row["requiredFactGroups"]:
                row["requiredFactGroups"] = [["错误标注"]]
        self.freeze()
        self.index.clear()
        self.events.clear()
        self.args.output = self.root / "control.json"
        second = client.run(self.args)
        self.assertEqual(expected, self.events)
        self.assertEqual(second["summary"]["citationScreenPasses"], 20)

    def test_archived_inputs_and_relabelled_question_are_rejected_before_network(self):
        for folder in ("natural-v1", "public-policy-v1"):
            path = ARCHIVE / folder
            with self.assertRaisesRegex(ValueError, "offline-only"):
                client.load_dataset(path, digest((path / "freeze.json").read_bytes()))
        old = json.loads((ARCHIVE / "natural-v1" / "questions40.json").read_bytes())
        self.questions[20]["question"] = old["questions"][0]["question"] + "  "
        self.freeze()
        with self.assertRaisesRegex(ValueError, "offline-only"):
            client.run(self.args)
        self.assertFalse(self.events)

    def test_changed_manifest_questions_or_corpus_cannot_start(self):
        for name in ("freeze.json", "questions40.json", "corpus/policy4.md"):
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "frozen bytes changed"):
                client.run(self.args)
            path.write_bytes(original)
        self.assertFalse(self.events)

    def test_racing_collectors_cannot_both_upload_or_ask(self):
        barrier = threading.Barrier(2, timeout=5)

        def start():
            barrier.wait()
            try:
                return client.run(self.args)["summary"]["plannedCalls"]
            except (FileExistsError, ValueError):
                return 0

        with ThreadPoolExecutor(2) as pool:
            results = [pool.submit(start) for _ in range(2)]
            self.assertEqual(sorted(f.result(timeout=10) for f in results), [0, 80])
        self.assertEqual(sum(m == "PUT" for m, _, _ in self.events), 6)
        self.assertEqual(sum(m == "POST" for m, _, _ in self.events), 80)

    def test_scope_change_or_portable_service_is_not_accepted(self):
        selected = [{"documentId": "expected", "version": 1}]
        for field, value in (("id", "foreign"), ("version", 2), ("state", "pending"), ("portable", True)):
            row = dict(id="expected", version=1, state="ready", portable=False)
            row[field] = value
            with patch.object(client, "list_documents", return_value=[row]), self.assertRaises(RuntimeError):
                client.check_scope("http://localhost", "demo", "policy", "test", 1, selected)

    def test_rejects_stale_or_unrelated_citations_before_persistence(self):
        original = {"answer": "不可保存[1]", "sources": [
            dict(ref=1, chunk="c", version=1, document="doc", text="不可保存")]}
        for key, value in (("version", 2), ("ref", True), ("ref", 2), ("document", "foreign"), ("chunk", "")):
            bad = copy.deepcopy(original)
            bad["sources"][0][key] = value
            checked = client.checked_response(bad, {"doc": 1})
            self.assertTrue(checked["protocolError"])
            self.assertNotIn("不可保存", str(checked))
        with self.assertRaises(urllib.error.HTTPError):
            client.NoRedirect().redirect_request(
                urllib.request.Request("https://example.invalid"), None, 302, "", {}, "https://other.invalid"
            )

    def test_archived_commands_are_offline_only(self):
        for path in (ARCHIVE / "public-policy-v1/run_deepseek_zero_tuning.py",
                     ARCHIVE / "natural-v1/run_service_holdout.py", ROOT / "replay.py"):
            result = subprocess.run([sys.executable, "-B", str(path)], capture_output=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertRegex(result.stderr, b"Historical receipt|Archived service|Offline replay")


if __name__ == "__main__":
    unittest.main(verbosity=2)
