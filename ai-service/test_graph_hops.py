"""Synthetic graph traversal contracts, independent of the benchmark and its labels."""
import unittest
from collections import Counter
from unittest.mock import patch

from graph_index import PolicyGraphIndex, terms


def make_index(rows):
    facts = []
    clauses = {}
    for cid, doc, head, relation, tail in rows:
        facts.append(dict(subject=head, relation=relation, target=tail, docId=doc, clauseId=cid))
        clause = clauses.setdefault(cid, dict(clauseId=cid, docId=doc, text=""))
        clause["text"] += f"{head} {relation} {tail}。"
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


if __name__ == "__main__":
    unittest.main()
