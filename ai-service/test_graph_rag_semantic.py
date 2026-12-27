import math
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backends
import graph_rag


class GraphRagSemanticDisambiguationTests(unittest.TestCase):
    def test_canonicalize_entity_and_entity_key_disambiguate_hq_vs_branches(self):
        # normalize_entity keeps raw surface name while stripping outer brackets/quotes
        self.assertEqual(graph_rag.normalize_entity("「图书馆总馆」"), "图书馆总馆")

        # Main library synonyms merge into canonical "图书馆"
        for alias in ("图书馆总馆", "图书馆主馆", "校图书馆", "图书馆本部", "《图书馆（总馆）》"):
            self.assertEqual(graph_rag.canonicalize_entity(alias), "图书馆", alias)
            self.assertEqual(graph_rag.entity_key(alias), graph_rag.entity_key("图书馆"), alias)

        # Directional and sub-branch libraries MUST remain distinct
        for branch in ("图书馆东馆", "东馆", "西馆", "图书馆西馆", "图书馆(东馆)"):
            self.assertNotEqual(graph_rag.canonicalize_entity(branch), "图书馆", branch)
            self.assertNotEqual(graph_rag.entity_key(branch), graph_rag.entity_key("图书馆"), branch)

        # Common campus facility aliases
        for alias in ("综合体育馆", "主体育馆", "校体育馆"):
            self.assertEqual(graph_rag.canonicalize_entity(alias), "体育馆", alias)
        self.assertNotEqual(graph_rag.canonicalize_entity("体育馆(东区)"), "体育馆")

        for alias in ("公共报告厅组", "报告厅组", "中心报告厅组"):
            self.assertEqual(graph_rag.canonicalize_entity(alias), "报告厅组", alias)

        for alias in ("南侧教学楼", "南教"):
            self.assertEqual(graph_rag.canonicalize_entity(alias), "南侧教学楼", alias)
            self.assertEqual(graph_rag.entity_key(alias), graph_rag.entity_key("南侧教学楼"), alias)

        for alias in ("北教学楼", "北教"):
            self.assertEqual(graph_rag.canonicalize_entity(alias), "北教楼", alias)

        self.assertEqual(graph_rag.canonicalize_entity("教学楼B"), "教学楼B")
        self.assertEqual(graph_rag.canonicalize_entity("实验楼A"), "实验楼A")
        self.assertEqual(graph_rag.entity_key("实验楼A"), graph_rag.entity_key("实验楼A"))

        for alias in ("主田径场", "标准田径场"):
            self.assertEqual(graph_rag.canonicalize_entity(alias), "田径场", alias)

        # Ensure "校史馆" is not stripped to "史馆"
        self.assertEqual(graph_rag.canonicalize_entity("校史馆"), "校史馆")

    def test_index_merges_canonical_entities_and_preserves_aliases(self):
        rows = [
            {"id": "chunk-1", "text": "图书馆总馆每日开放时间为07:30-22:30。"},
            {"id": "chunk-2", "text": "图书馆入馆需使用校园一卡通刷卡，校图书馆提供静音研讨间。"},
            {"id": "chunk-3", "text": "图书馆东馆开放时间为08:00-21:30。"},
        ]
        llm_outputs = [
            '[["图书馆总馆", "开放时间", "07:30-22:30"]]',
            '[["图书馆", "入馆凭证", "校园一卡通"], ["校图书馆", "提供", "静音研讨间"]]',
            '[["图书馆东馆", "开放时间", "08:00-21:30"]]',
            "图书馆与一卡通及研讨间服务摘要。",
            "图书馆东馆开放时间摘要。",
        ]
        tx_mock = MagicMock()
        tx_mock.run.return_value.consume.return_value = None
        session_mock = MagicMock()
        session_mock.__enter__.return_value = session_mock
        session_mock.__exit__.return_value = False
        session_mock.execute_write.side_effect = lambda fn: fn(tx_mock)
        driver_mock = MagicMock()
        driver_mock.session.return_value = session_mock

        with patch.object(graph_rag, "schema"), \
             patch.object(graph_rag, "driver", return_value=driver_mock), \
             patch.object(graph_rag, "generate", side_effect=llm_outputs):
            graph_rag.index("u1", "default", "doc-lib", 3, rows)

        self.assertEqual(tx_mock.run.call_count, 3)
        edge_call = tx_mock.run.call_args_list[1]
        cypher_edges = edge_call.args[0]
        written_edges = edge_call.kwargs["edges"]

        self.assertIn("SET a.aliases=e.a_aliases", cypher_edges)
        self.assertIn("SET b.aliases=e.b_aliases", cypher_edges)
        self.assertEqual(len(written_edges), 4)

        sources = [e["a"] for e in written_edges]
        self.assertEqual(sources.count("图书馆"), 3)
        self.assertEqual(sources.count("图书馆东馆"), 1)
        self.assertNotIn("图书馆总馆", sources)
        self.assertNotIn("校图书馆", sources)

        lib_edge = next(e for e in written_edges if e["a"] == "图书馆")
        self.assertIn("图书馆", lib_edge["a_aliases"])
        self.assertIn("图书馆总馆", lib_edge["a_aliases"])
        self.assertIn("校图书馆", lib_edge["a_aliases"])
        self.assertNotIn("图书馆东馆", lib_edge["a_aliases"])

    def test_semantic_vector_and_cosine_similarity_properties(self):
        vec_a = graph_rag.semantic_vector("图书馆总馆")
        vec_b = graph_rag.semantic_vector("图书馆")
        vec_branch = graph_rag.semantic_vector("图书馆东馆")

        self.assertEqual(len(vec_a), 256)
        norm_a = math.sqrt(sum(x * x for x in vec_a))
        self.assertAlmostEqual(norm_a, 1.0, places=6)
        self.assertAlmostEqual(graph_rag.cosine_similarity(vec_a, vec_b), 1.0, places=6)
        self.assertLess(graph_rag.cosine_similarity(vec_b, vec_branch), 0.92)

        self.assertEqual(graph_rag.semantic_vector(""), [0.0] * 256)
        self.assertEqual(graph_rag.cosine_similarity([], []), 0.0)

        q_vec = graph_rag.semantic_vector("去哪找回落下的物品")
        target_vec = graph_rag.semantic_vector("南侧教学楼 失物招领办理处 一层服务台")
        noise_vec = graph_rag.semantic_vector("田径场 举办 秋季运动会")
        self.assertGreater(graph_rag.cosine_similarity(q_vec, target_vec), 0.35)
        self.assertGreater(
            graph_rag.cosine_similarity(q_vec, target_vec),
            graph_rag.cosine_similarity(q_vec, noise_vec) + 0.25,
        )

        # Optional dense encoder path when GRAPH_DENSE_ENCODER=1
        graph_rag._cached_semantic_vector.cache_clear()
        with patch.dict(os.environ, {"GRAPH_DENSE_ENCODER": "1"}), \
             patch.object(backends, "encode", return_value=[[3.0, 4.0, 0.0]]):
            dense_vec = graph_rag.semantic_vector("失物招领")
        self.assertEqual(len(dense_vec), 3)
        self.assertAlmostEqual(dense_vec[0], 0.6, places=6)
        self.assertAlmostEqual(dense_vec[1], 0.8, places=6)
        graph_rag._cached_semantic_vector.cache_clear()

    def test_rank_edges_and_communities_handle_paraphrases_and_synonyms(self):
        edges = [
            {"source": "图书馆", "relation": "开放时间", "target": "07:30-22:30", "chunk": "c1", "doc": "d1"},
            {"source": "体育馆", "relation": "场地借用", "target": "智慧校园小程序", "chunk": "c2", "doc": "d1"},
            {"source": "南侧教学楼", "relation": "失物招领办理处", "target": "一层服务台", "chunk": "c3", "doc": "d2"},
            {"source": "图书馆东馆", "relation": "开放时间", "target": "08:00-21:30", "chunk": "c4", "doc": "d3"},
        ]

        # Paraphrased lost-and-found query without exact keyword overlap
        ranked_lost = graph_rag.rank_edges(edges, "去哪找回落下的物品")
        self.assertEqual(ranked_lost[0]["source"], "南侧教学楼")
        self.assertEqual(ranked_lost[0]["relation"], "失物招领办理处")

        # Querying "图书馆总馆几点关门" matches canonical "图书馆" ahead of "图书馆东馆"
        ranked_hq = graph_rag.rank_edges(edges, "图书馆总馆几点关门")
        self.assertEqual(ranked_hq[0]["source"], "图书馆")

        # Querying "图书馆东馆几点关门" specifically ranks "图书馆东馆" #1
        ranked_east = graph_rag.rank_edges(edges, "图书馆东馆几点关门")
        self.assertEqual(ranked_east[0]["source"], "图书馆东馆")

        groups = [
            {"summary": "校园食堂供餐时段与夜宵窗口说明", "chunks": ["c1"], "doc": "d1"},
            {"summary": "场馆预约流程与线上订场规则汇总", "chunks": ["c2"], "doc": "d2"},
            {"summary": "校园遗失物品拾获登记与失物招领认领流程", "chunks": ["c3"], "doc": "d3"},
        ]
        ranked_comm = graph_rag.rank_communities(groups, "东西丢了去哪找回", limit=2)
        self.assertEqual(ranked_comm[0]["doc"], "d3")

    def test_search_expands_canonical_terms_and_triggers_vector_fallback(self):
        fallback_pool = [
            {"source": "图书馆", "relation": "开放时间", "target": "07:30-22:30", "chunk": "c1", "doc": "d1", "version": 1},
            {"source": "体育馆", "relation": "举办", "target": "春季篮球赛", "chunk": "c2", "doc": "d1", "version": 1},
            {"source": "南侧教学楼", "relation": "失物招领办理处", "target": "一层服务台", "chunk": "c3", "doc": "d2", "version": 1},
        ]
        run_calls = []

        def fake_run(cypher, **params):
            run_calls.append((cypher, params))
            if "CONTAINS" in cypher:
                # Simulate zero lexical Cypher hits for a paraphrased query
                return []
            if "CAMPUS_FACT" in cypher:
                return list(fallback_pool)
            return []

        with patch.object(graph_rag, "run", side_effect=fake_run):
            result = graph_rag.search("u1", "default", {"d1": 1, "d2": 1}, "去哪找回落下的物品", "local")

        # First call is lexical Cypher, second call is vector-recall fallback (LIMIT 256)
        self.assertEqual(len(run_calls), 2)
        self.assertIn("LIMIT 256", run_calls[1][0])
        self.assertGreaterEqual(len(result["edges"]), 1)
        self.assertEqual(result["edges"][0]["source"], "南侧教学楼")
        self.assertEqual(result["edges"][0]["relation"], "失物招领办理处")
        # Unrelated zero-similarity edges are filtered out!
        returned_sources = {e["source"] for e in result["edges"]}
        self.assertNotIn("体育馆", returned_sources)

        # Verify canonical entity expansion in lexical search parameters
        lexical_params = []

        def capture_lexical(cypher, **params):
            lexical_params.append(params)
            return [fallback_pool[0]] * 12

        with patch.object(graph_rag, "run", side_effect=capture_lexical):
            res_lib = graph_rag.search("u1", "default", {"d1": 1}, "图书馆总馆几点关门", "local")

        self.assertEqual(len(lexical_params), 1)
        self.assertIn("图书馆", lexical_params[0]["terms"])
        self.assertIn("图书馆总馆", lexical_params[0]["terms"])
        self.assertNotIn("图书馆东馆", lexical_params[0]["terms"])
        self.assertEqual(res_lib["edges"][0]["source"], "图书馆")


if __name__ == "__main__":
    unittest.main()
