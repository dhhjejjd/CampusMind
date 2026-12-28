"""Synthetic graph traversal contracts, independent of the benchmark and its labels."""
import unittest
from collections import Counter
from unittest.mock import patch

from graph_index import PolicyGraphIndex, terms
from graph_index_v1 import PolicyGraphIndex as PolicyGraphIndexV1


def make_index(rows):
    facts = []
    clauses = {}
    for cid, doc, head, relation, tail in rows:
        facts.append(dict(subject=head, relation=relation, target=tail, docId=doc, clauseId=cid))
        clause = clauses.setdefault(cid, dict(clauseId=cid, docId=doc, text=""))
        clause["text"] += f"{head} {relation} {tail}。"
    return PolicyGraphIndex(facts, list(clauses.values()))


def make_policy_index(rows):
    facts = []
    clauses = {}
    for cid, doc, year, text, edges in rows:
        clauses[cid] = dict(clauseId=cid, docId=doc, effectiveYear=year, heading=text[:12], text=text)
        for subject, relation, target in edges:
            facts.append(dict(subject=subject, relation=relation, target=target,
                              docId=doc, clauseId=cid, effectiveYear=year))
    return PolicyGraphIndex(facts, list(clauses.values()))


class GraphHopsTest(unittest.TestCase):
    def test_hubs_keep_cross_document_chain_in_compound_search(self):
        # The answer is neither an explicit query entity nor near the start of either adjacency list.
        rows = [(f"a{i}", "course", "补考", "登记", f"窗口{i}") for i in range(120)]
        rows += [(f"b{i}", "course", "学籍核验", "重修核对", f"材料{i}") for i in range(120)]
        rows += [("source", "course", "补考", "重修前须办", "学籍核验"),
                 ("target", "records", "学籍核验", "重修核对", "退学手续")]
        for order in (rows, list(reversed(rows))):
            index = make_index(order)
            self.assertGreater(len(index.by_entity["补考"]), 100)
            self.assertGreater(len(index.by_entity["学籍核验"]), 100)
            for word in ("和", "与", "及"):
                with self.subTest(word=word, first=order[0][0]):
                    result = index.search("补考" + word + "重修", limit=5)
                    ids = {row["clauseId"] for row in result["evidence"]}
                    self.assertTrue({"source", "target"} <= ids, ids)
                    chain = next(c for c in result["evidenceChains"] if c["clauseId"] == "target")
                    self.assertEqual(chain["root"], "补考")
                    self.assertEqual(chain["path"], ["source", "target"])
                    self.assertEqual([index.triples[i]["clauseId"] for i in chain["edges"]], chain["path"])

    def test_query_property_and_bm25_anchor_allow_a_high_degree_unnamed_root(self):
        rows = [(f"n{i}", "admin", "教务处", "备案", f"凭证{i}") for i in range(128)]
        rows += [("other", "forms", "病假", "登记", "假条"),
                 ("source", "admin", "教务处", "延期审批", "证明核验"),
                 ("target", "limits", "证明核验", "截止于", "三个工作日")]
        rows += [(f"p{i}", "limits", "证明核验", "截止于", f"第{i}周") for i in range(128)]
        index = make_index(rows)
        query = "病假与延期审批多久"
        self.assertNotIn("教务处", index._nodes(query))
        paths = list(index._walk("教务处", set(terms(query))))
        self.assertIn("三个工作日", {node for node, chain in paths if len(chain) == 2})
        scored = index._bm25(query)
        _, chains = index._paths(query, ["other", "source"], scored)
        self.assertEqual(chains["target"]["path"], ["source", "target"])

    def test_cross_document_path_beats_same_document_and_direct_path(self):
        index = make_index([("direct", "course", "补考", "登记", "开课"),
                            ("source", "course", "补考", "要求", "学籍"),
                            ("same", "course", "学籍", "登记", "凭据"),
                            ("cross", "records", "学籍", "登记", "证明")])
        scores, _ = index._paths("补考", [], {})
        self.assertGreater(scores["cross"], scores["direct"])
        self.assertGreater(scores["cross"], scores["same"])

    def test_short_facets_are_ranked_independently(self):
        index = make_index([])
        with patch.object(index, "_bm25", return_value={}) as rank:
            index._facets("补考和重修与退学及病假、退宿，以及复学手续，及格，参与", [])
        self.assertEqual([call.args[0].strip() for call in rank.call_args_list],
                         ["补考", "重修", "退学", "病假", "退宿", "复学手续", "及格", "参与"])

    def test_query_budget_applies_across_roots_and_parallel_edges(self):
        rows = [(f"r{i}", "d", f"事项{i}", "需要", "材料") for i in range(40)]
        rows += [(f"p{i}", "d", "事项0", "申报", "材料") for i in range(12)]
        index = make_index(rows)
        query = "、".join(f"事项{i}" for i in range(40))
        with patch.object(index, "_walk", wraps=index._walk) as walk:
            index.search(query)
        self.assertEqual(walk.call_count, index._MAX_ROOTS)
        paths = list(index._walk("事项0", terms(query)))
        self.assertGreater(sum(len(ids) == 1 for _, ids in paths), 1)
        self.assertLessEqual(sum(len(ids) == 2 for _, ids in paths), index._FANOUT)

    def test_walk_is_bounded_and_excludes_cycles_reused_clauses_and_third_hops(self):
        rows = [(f"r{i}", "d", "起点", "关联", f"枢纽{i}") for i in range(40)]
        rows += [(f"t{i}-{j}", "b", f"枢纽{i}", "关联", f"终点{i}-{j}")
                 for i in range(40) for j in range(80)]
        index = make_index(rows)
        paths = list(index._walk("起点", set(terms("起点"))))
        fanout = Counter(ids[0] for _, ids in paths if len(ids) == 2)
        self.assertGreater(len(fanout), 0)
        self.assertLessEqual(len(fanout), 24)
        self.assertLessEqual(max(fanout.values()), 24)
        self.assertLessEqual(len(paths), 24 * 25)
        index = make_index([("a", "d", "起点", "关联", "桥梁"),
                            ("a", "d", "桥梁", "关联", "重复"),
                            ("b", "d", "桥梁", "关联", "终点"),
                            ("c", "d", "终点", "关联", "第三跳")])
        self.assertEqual({end for end, _ in index._walk("起点", set(terms("起点")))},
                         {"桥梁", "终点"})

    def test_adaptive_v2_keeps_core_and_adds_only_cross_document_bridge(self):
        rows = []
        for i in range(6):
            rows.append((f"core{i}", "core", 2025, "补考 毕业审核 补考 毕业审核 核心条款",
                         [("补考", "核心规则", f"规则{i}")]))
        rows += [
            ("bridge-source", "rules", 2025, "补考合格后可以申请毕业审核",
             [("补考", "合格后申请", "合格")]),
            ("bridge-target", "records", 2025, "合格后办理毕业审核证明",
             [("合格", "办理", "毕业审核")]),
            ("same-document-noise", "rules", 2025, "补考后校内食堂充值说明",
             [("补考", "顺便提及", "食堂")]),
        ]
        index = make_policy_index(rows)
        query = "补考和毕业审核分别需要哪些材料"
        bm25 = [row["clauseId"] for row in index.bm25_search(query, 10)]
        adaptive = index.search_adaptive_v2(query, limit=10)
        ids = [row["clauseId"] for row in adaptive["evidence"]]
        self.assertEqual(ids[:6], bm25[:6])
        self.assertIn("bridge-target", ids[6:])
        self.assertNotIn("same-document-noise", ids)
        chain = next(row for row in adaptive["evidenceChains"] if row["clauseId"] == "bridge-target")
        self.assertEqual(chain["path"], ["bridge-source", "bridge-target"])
        self.assertEqual({index.triples[i]["docId"] for i in chain["edges"]}, {"rules", "records"})

    def test_adaptive_v2_adds_explicit_old_version_without_displacing_bm25(self):
        rows = [
            ("new-version", "rule", 2017, "病假期限为五日，病假申请须提交证明", []),
            ("old-version", "oldrule", 2005, "病假最长三日，旧版病假手续另行规定", []),
            ("other", "notes", 2020, "宿舍消防安全检查记录", []),
        ]
        index = make_policy_index(rows)
        query = "2005版和2017版的病假期限分别是多少天？"
        bm25 = [row["clauseId"] for row in index.bm25_search(query, 10)]
        adaptive = index.search_adaptive_v2(query, limit=10)
        ids = [row["clauseId"] for row in adaptive["evidence"]]
        self.assertEqual(ids[:len(bm25[:6])], bm25[:6])
        self.assertIn("old-version", ids)
        self.assertIn("new-version", ids)

    def test_adaptive_v2_returns_bm25_unchanged_without_missing_facets(self):
        rows = [(f"rule{i}", "rule", 2025, f"补考成绩复查规则{i}" + "说明" * (i + 1), [])
                for i in range(12)]
        index = make_policy_index(rows)
        query = "补考成绩复查规则"
        expected = [row["clauseId"] for row in index.bm25_search(query, 10)]
        actual = index.search_adaptive_v2(query, limit=10)
        self.assertEqual([row["clauseId"] for row in actual["evidence"]], expected)
        self.assertEqual(actual["evidenceChains"], [])

    def test_adaptive_v2_preserves_single_document_multifacet_bm25(self):
        rows = [(f"rule{i}", "rule", 2025,
                 f"缓考申请和补考成绩复查规则{i}" + "说明" * (i + 1), [])
                for i in range(12)]
        index = make_policy_index(rows)
        query = "缓考申请和补考成绩复查分别怎么办"
        expected = [row["clauseId"] for row in index.bm25_search(query, 10)]
        actual = index.search_adaptive_v2(query, limit=10)
        self.assertEqual([row["clauseId"] for row in actual["evidence"]], expected)
        self.assertEqual(actual["evidenceChains"], [])

    def test_adaptive_v2_does_not_spend_bridge_slot_on_generic_institution_terms(self):
        rows = []
        for index in range(6):
            rows.append((
                f"core{index}", "core", 2025,
                "补考 毕业审核 学校 规定 " * 8,
                [("补考", "核心规则", f"规则{index}")],
            ))
        rows += [
            ("bridge-source", "rules", 2025, "补考合格后可以申请毕业审核",
             [("补考", "合格后申请", "合格")]),
            ("bridge-target", "records", 2025, "合格后办理毕业审核证明",
             [("合格", "办理", "毕业审核")]),
            ("generic-source", "generic-a", 2025, "补考 学校 规定",
             [("补考", "通用", "学校")]),
            ("generic-target", "generic-b", 2025, "学校 规定 学生",
             [("学校", "通用", "学生")]),
        ]
        index = make_policy_index(rows)
        result = index.search_adaptive_v2(
            "补考和毕业审核学校规定分别需要哪些材料", limit=10)
        ids = [row["clauseId"] for row in result["evidence"]]
        self.assertEqual(ids[:6], [f"core{index}" for index in range(6)])
        self.assertIn("bridge-target", ids[6:])
        self.assertNotIn("generic-target", ids[6:])

    def test_legacy_search_remains_byte_for_byte_compatible(self):
        rows = [("source", "course", "补考", "要求", "学籍"),
                ("target", "records", "学籍", "登记", "证明")]
        current = make_policy_index([(cid, doc, 2025, f"{a} {rel} {b}", [(a, rel, b)])
                                     for cid, doc, a, rel, b in rows])
        legacy = PolicyGraphIndexV1(current.triples, list(current.clauses.values()))
        self.assertEqual(current.search("补考和学籍证明", limit=10),
                         legacy.search("补考和学籍证明", limit=10))


if __name__ == "__main__":
    unittest.main()
