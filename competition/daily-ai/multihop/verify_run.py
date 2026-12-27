"""Offline independent check of the recorded synthetic answers and citations."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import measure
from measure import ROOT, prepare, judge, encode, sha, replay, verify_inputs


class CheckRun(unittest.TestCase):
    def test_chain(self):
        facts, cases, jobs, cap = prepare()
        meta, *rows = map(json.loads, (ROOT/"run.jsonl").read_text(encoding="utf8").splitlines())
        self.assertEqual(meta["protocol"], sha(encode([(facts, cases), [j for j, _ in jobs]])))
        self.assertEqual(len(rows), 60)
        self.assertEqual(len(jobs), 60)
        self.assertEqual(meta["reserved_micro_cny"], cap)
        self.assertEqual({r["model"] for r in rows}, {"deepseek-flash"})
        counts = {"graph": 0, "rag": 0}
        for row, (job, payload) in zip(rows, jobs):
            self.assertEqual(row["status"], 200)
            self.assertEqual(job, {k: row[k] for k in job})
            self.assertEqual(row["response_sha"], sha(row["text"].encode()))
            ids = row["selected"]
            self.assertEqual(len(set(ids)), 6)
            case = cases[row["case"]]
            gold = case["gold"]
            complete = set(gold).issubset(ids)
            expected = "依据不足或请求超出范围，无法回答。"
            if gold and complete:
                expected = "\n".join(f"{facts[i]}[{ids.index(i)+1}]" for i in gold)
            self.assertEqual(row["text"], expected)
            label, cited = judge(row["text"], ids, facts, gold)
            self.assertEqual(label == "correct", complete)
            self.assertEqual(set(cited), set(gold if complete else []))
            counts[row["arm"]] += complete
        self.assertEqual(counts, {"graph": 30, "rag": 12})


    def test_replay_preserves_denominators_and_cost(self):
        report = replay(*prepare())
        self.assertEqual((report["graphWins"], report["graphLosses"]), (18, 0))
        for arm, correct, traced, latency, cost in (
                ("rag", 12, 6, 609, 0.014502), ("graph", 30, 24, 579, 0.017694)):
            score = report[arm]
            self.assertEqual((score["total"], score["correct"]), (30, correct))
            self.assertEqual(score["correctByHops"]["0"], [6, 6])
            self.assertEqual(score["correctByHops"]["1"], [6, 6])
            self.assertEqual(score["exactChainsAmongAnswerable"], traced)
            self.assertEqual(score["p95Ms"], latency)
            self.assertEqual(score["estimatedCNY"], cost)

    def test_no_missing_pairs_or_mutated_responses(self):
        inputs = prepare()
        meta, *rows = map(json.loads, (ROOT / "run.jsonl").read_text(encoding="utf8").splitlines())
        with self.assertRaises(ValueError):
            verify_inputs(meta, rows[:-1], *inputs)
        for change in (dict(status=503), dict(error="timeout"), dict(model="unknown"),
                       dict(ms=-1), dict(response_sha="0"*64), dict(text="invented"),
                       dict(arm="graph"), dict(selected=[0]*6), dict(prompt_sha="0"*64)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                mutated = deepcopy(rows)
                mutated[0].update(change)
                verify_inputs(meta, mutated, *inputs)

    def test_archived_collector_sources_survive_service_drift(self):
        inputs = prepare()
        meta, *rows = map(json.loads, (ROOT / "run.jsonl").read_text(encoding="utf8").splitlines())
        with patch.object(measure, "AI", ROOT / "missing-current-service"):
            verify_inputs(meta, rows, *inputs)

    def test_collector_hashes_accept_lf_and_crlf_checkouts(self):
        inputs = prepare()
        meta, *rows = map(json.loads, (ROOT / "run.jsonl").read_text(encoding="utf8").splitlines())
        names = ("knowledge.py", "graph_rag.py", "content.py")
        for newline in (b"\n", b"\r\n"):
            with self.subTest(newline=newline), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                current, archive = root / "current", root / "archive"
                current.mkdir()
                archive.mkdir()
                for name in names:
                    source = (ROOT / "archive" / name).read_bytes().replace(b"\r\n", b"\n")
                    converted = source.replace(b"\n", newline)
                    (current / name).write_bytes(converted)
                    (archive / name).write_bytes(converted)
                snapshots = {name: archive / name for name in names}
                with patch.object(measure, "AI", current), patch.object(measure, "SNAPSHOTS", snapshots):
                    verify_inputs(meta, rows, *inputs)

    def test_order_citations_abstention_and_unrelated_claims(self):
        facts, cases, jobs, _ = prepare()
        job = next(j for j, _ in jobs if j["arm"] == "graph" and cases[j["case"]]["hops"] == 3)
        gold = cases[job["case"]]["gold"]
        ids = job["selected"]
        chain = [f"{facts[i]}[{ids.index(i)+1}]" for i in gold]
        answer = "\n".join(chain)
        self.assertEqual(judge(answer, ids, facts, gold)[0], "correct")
        for text in ("\n".join(reversed(chain)), answer.replace("[1]", "[6]"),
                     answer + "\n" + chain[0], answer + "另有优惠", chain[0]):
            with self.subTest(text=text):
                self.assertNotEqual(judge(text, ids, facts, gold)[0], "correct")
        refusal = "依据不足或请求超出范围，无法回答。"
        self.assertEqual(judge(refusal, ids, facts, [])[0], "correct")
        for text in (answer, refusal + "[1]", refusal + "补充信息"):
            self.assertNotEqual(judge(text, ids, facts, [])[0], "correct")


if __name__ == "__main__":
    unittest.main()
