"""Offline graph extraction regressions. No model, question or answer files."""
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_graph_index as builder
import freeze


def facts(text, **kwargs):
    row = dict(docId="rules", clauseId="section", heading="学生管理规定",
               effectiveYear=2025, text=text)
    return list(builder.annotate({**row, **kwargs}))


class GraphExtractionTests(unittest.TestCase):
    def test_repeated_bound_is_attached_to_each_local_award(self):
        rows = facts("（二）省部级：一等奖3学分，二等奖2学分，三等奖1学分，优秀奖1学分。")
        self.assertEqual([(r["relation"], r["target"]) for r in rows], [
            ("一等奖", "3学分"), ("二等奖", "2学分"), ("三等奖", "1学分"), ("优秀奖", "1学分"),
        ])

    def test_same_number_different_entities_and_subclauses(self):
        rows = facts("病假上限3天、事假上限3天，续假上限3天；初审时限：3天。")
        self.assertEqual([(r["subject"], r["relation"]) for r in rows if r["target"] == "3天"], [
            ("病假", "病假上限"), ("事假", "事假上限"), ("续假", "续假上限"), ("学生管理规定", "初审时限"),
        ])

    def test_parentheses_long_labels_and_bare_fragments(self):
        label = "该类学业奖学金申请人上学期综合测评分数排名前"
        rows = facts(f"（一）{label}10%（含10%）；初审（时限3日）补件期3日，复核时限(含周末)为3日。"
                     "（二）为3日，3日。")
        limits = [(r["relation"], r["target"]) for r in rows if builder.LIMIT.fullmatch(r["target"])]
        self.assertEqual(limits, [(label, "10%"), ("时限", "3日"), ("补件期", "3日"), ("复核时限", "3日")])

    def test_ranges_and_dates_are_complete_values(self):
        rows = facts("本规定自2024年9月1日起施行，办理时限2至5个工作日，补助金额500.5元。")
        self.assertEqual([r["target"] for r in rows], ["2024年9月1日", "2至5个工作日", "500.5元"])

    def test_units_thresholds_and_exceptions_do_not_become_truncated_durations(self):
        rows = facts("对未满18周岁的学生，病假在三天以上至二周以内。学生经补考及格，但其质量绩点为1。"
                     "缓考学生应参加下一学期的补考。病假累计超过一学期总学时的三分之一者，应办理休学手续。")
        targets = {r["target"] for r in rows}
        self.assertTrue({"18周岁", "三天以上至二周以内", "休学手续"} <= targets)
        self.assertFalse({"18周", "一学期", "二周"} & targets)
        self.assertIn(("学分绩点", "但其质量绩点为", "1"),
                      [(r["subject"], r["relation"], r["target"]) for r in rows])

    def test_administrative_nouns_do_not_create_false_obligations(self):
        self.assertFalse(facts("由负责人批准，学位授予单位备案。"))
        self.assertIn("请假手续", {r["target"] for r in facts("因病不能参加教学活动，须办理请假手续。")})

    def test_explicit_links_survive_without_spurious_heading_edges(self):
        rows = facts("为表彰先进，补考、重修后可以申请复学。")
        triples = {(r["subject"], r["relation"], r["target"]) for r in rows}
        self.assertIn(("补考", "并列提及", "重修"), triples)
        self.assertIn(("重修", "后可以申请", "复学"), triples)
        self.assertFalse({"涉及", "同条涉及", "为"} & {r["relation"] for r in rows})
        self.assertEqual(facts("为规范日常管理，制定本规定。"), [])

    def test_numeric_provenance_and_distinct_conditions(self):
        rows = facts("如因病休学的，办理期3日，但特殊情况除外。如因事休学的，办理期3日。")
        first, second = [r for r in rows if r["target"] == "3日"]
        self.assertEqual(first["conditions"], ["如因病休学的"])
        self.assertEqual(first["exceptions"], ["但特殊情况除外"])
        self.assertEqual(second["conditions"], ["如因事休学的"])
        self.assertEqual(second["exceptions"], [])
        for row in (first, second):
            self.assertEqual((row["docId"], row["clauseId"], row["effectiveYear"]), ("rules", "section", 2025))

    def test_data_driven_metadata_and_corpus_integrity(self):
        index = builder.build()
        sources = {d["docId"]: d for d in json.loads((builder.HERE / "sources.json").read_bytes())}
        original = builder.read_clauses()
        self.assertEqual(index.tenant, (None, None))
        for doc, source in sources.items():
            rows = [c for c in original if c["docId"] == doc]
            serialized = "".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) + "\n" for c in rows)
            self.assertEqual(hashlib.sha256(serialized.encode()).hexdigest(), source["clausesSha256"])
            self.assertEqual(len(rows), source["count"])
        self.assertEqual(index.clauses, {
            c["clauseId"]: dict(c, policyTitle=sources[c["docId"]]["title"], policyScope=sources[c["docId"]]["scope"])
            for c in original
        })
        for row in index.triples:
            self.assertNotIn(row["relation"], {"为", "涉及", "同条涉及"})
            if builder.LIMIT.fullmatch(row["target"]):
                self.assertIsNone(builder.BOUNDARY.search(row["relation"]), row)
                self.assertIn(row["target"], index.clauses[row["clauseId"]]["text"])

    def test_freeze_provenance_uses_raw_clauses_not_enriched_index_rows(self):
        docs, questions, gold = [
            json.loads((builder.HERE / name).read_bytes())
            for name in ("sources.json", "questions120.json", "gold.json")
        ]
        raw = builder.read_clauses()
        enriched = list(builder.build().clauses.values())
        self.assertNotEqual(raw, enriched)
        freeze.validate(raw, docs, questions, gold)
        with self.assertRaises(ValueError):
            freeze.validate(enriched, docs, questions, gold)

    def test_index_builder_cannot_read_question_or_answer_key(self):
        original_bytes = Path.read_bytes
        original_text = Path.read_text

        def guard_bytes(path, *args, **kwargs):
            if path.name in {"questions120.json", "gold.json"}:
                raise AssertionError("retrieval builder opened evaluation labels")
            return original_bytes(path, *args, **kwargs)

        def guard_text(path, *args, **kwargs):
            if path.name in {"questions120.json", "gold.json"}:
                raise AssertionError("retrieval builder opened evaluation labels")
            return original_text(path, *args, **kwargs)

        with patch.object(Path, "read_bytes", guard_bytes), patch.object(Path, "read_text", guard_text):
            index = builder.build()
        self.assertGreater(len(index.clauses), 1000)

    def test_ci_graph_gate_is_offline_and_does_not_launch_benchmark(self):
        workflow = (builder.HERE.parents[2] / ".github" / "workflows" / "ci.yml").read_text(encoding="utf8")
        section = workflow.split("Check policy graph extraction offline", 1)[1].split(
            "Audit archived public-document control and test service protocol offline", 1
        )[0]
        self.assertIn("verify_frozen_baseline.py --verify", section)
        self.assertIn("test_build_graph_index.py", section)
        self.assertNotIn("run_benchmark_v2.py", section)
        self.assertNotIn("DEEPSEEK_API_KEY", section)


if __name__ == "__main__":
    unittest.main()
