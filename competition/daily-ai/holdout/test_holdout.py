"""Exercise actual IDs and request content, not just summary labels."""
import copy
from datetime import datetime
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import run_holdout as run
import verify_holdout as audit


class FixedControl(unittest.TestCase):
    def test_string_rrf_can_promote_seventh_chunk_and_rag_cannot_see_edges(self):
        chunks = [dict(id=f"c{i}", text="选课", doc="test", heading="", location="p") for i in range(7)]
        # With reversed dense order and forward sparse order, the middle
        # candidate is last on the two-way RRF. A third vote must move it.
        target = "c3"
        edges = [dict(source="课程", relation="要求", target="注册", chunk=target)]
        with patch.object(run.graph_rag, "rank_edges", return_value=edges) as rank:
            rag, src, graph = run.prepare("选课", chunks, edges, "rag")
            rank.assert_not_called()
            self.assertEqual(graph, {"edges": [], "communities": []})
            self.assertNotIn(target, [s["chunk"] for s in src])
            with patch.object(run.content, "rrf", wraps=run.content.rrf) as fuse:
                other, src, graph = run.prepare("选课", chunks, edges, "graph")
            self.assertTrue(all(type(k) is str for group in fuse.call_args.args for k in group))
            self.assertEqual(src[0]["chunk"], target)
            self.assertEqual(graph["edges"], edges)
            self.assertNotEqual(rag, other)
        with self.assertRaises(ValueError):
            run.rows_for_question("选课", chunks, [dict(edges[0], chunk="foreign")], "graph")

    def test_wrappers_are_lossless_and_invalid_claims_stay_rejected(self):
        src = [dict(ref=1, text="普通图书借阅三十天。")]
        statement = "普通图书借阅三十天。[1]"
        wrapper = '{"answer":"' + statement + '",}'
        for raw in (statement, wrapper, "\x60\x60\x60json\n" + wrapper + "\n\x60\x60\x60"):
            checked = run.adjudicate(raw, src)
            self.assertEqual((checked["answer"], checked["cited"], checked["error"]), (statement, [1], None))
        for raw in ("[1]", statement+"再延十天", statement+"[7]", "随意补考[1]",
                    run.knowledge.ABSTENTION_MESSAGE+"[1]", '{"answer":"坏","answer":"'+statement+'"}',
                    '{"answer":"'+statement+'","note":"伪造"}', wrapper+"多余", "无引用回答",
                    "\x60\x60\x60json\n"+wrapper+"\n\x60\x60\x60\n额外结论"):
            with self.subTest(raw=raw):
                result = run.adjudicate(raw, src)
                self.assertTrue(result["error"])
                self.assertFalse(result["abstained"])
                self.assertFalse(result["cited"])

    def test_real_receipt_is_paired_and_time_advances(self):
        receipt = json.loads((Path(__file__).parent / "receipt.json").read_bytes())
        self.assertGreater(datetime.fromisoformat(receipt["completedAt"]),
                           datetime.fromisoformat(receipt["startedAt"]))
        by_arm = {arm: {r["id"]: r["promptSha"] for r in receipt["rows"] if r["arm"] == arm}
                  for arm in ("rag", "graph")}
        self.assertEqual(len(by_arm["rag"]), 40)
        self.assertEqual(by_arm["rag"].keys(), by_arm["graph"].keys())
        self.assertTrue(all(by_arm["rag"][key] != by_arm["graph"][key] for key in by_arm["rag"]))
        self.assertGreater(audit.check_controls(receipt)[1], 0)
        for field in ("time", "sha", "graph"):
            altered = copy.deepcopy(receipt)
            if field == "time":
                altered["completedAt"] = altered["startedAt"]
            if field == "sha":
                for row in altered["rows"]:
                    row["promptSha"] = by_arm["rag"][row["id"]]
            if field == "graph":
                altered["rows"][0]["edgeCount"] = 1
            with self.assertRaises(ValueError):
                audit.check_controls(altered)

    def test_changed_payload_cannot_hide_behind_some_different_hashes(self):
        receipt = json.loads((Path(__file__).parent / "receipt.json").read_bytes())
        receipt["rows"][0]["promptSha"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "request mismatch"):
            audit.verify(receipt)


if __name__ == "__main__":
    unittest.main()
