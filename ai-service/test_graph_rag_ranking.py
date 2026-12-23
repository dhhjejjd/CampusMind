import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import graph_rag


class GraphRagRankingTest(unittest.TestCase):
    def test_rank_edges_prefers_exact_and_higher_coverage(self):
        edges = [
            {"source": "校园通用规则", "relation": "包含", "target": "说明", "chunk": "c1", "doc": "d1"},
            {"source": "体育馆", "relation": "举办", "target": "春季羽毛球赛", "chunk": "c2", "doc": "d1"},
            {"source": "图书馆总馆", "relation": "开放时间", "target": "22:00", "chunk": "c3", "doc": "d1"},
        ]
        ranked = graph_rag.rank_edges(edges, "体育馆羽毛球赛什么时候举办")
        self.assertEqual(ranked[0]["source"], "体育馆")
        self.assertEqual(ranked[0]["target"], "春季羽毛球赛")

    def test_rank_communities_uses_idf_weighting(self):
        groups = [
            {"summary": "校园活动报名与通用通知说明", "chunks": ["c1"], "doc": "d1"},
            {"summary": "校园活动报名与常规入场说明", "chunks": ["c2"], "doc": "d2"},
            {"summary": "校园活动换场冲突与ECDSA人脸设备核验说明", "chunks": ["c3"], "doc": "d3"},
        ]
        ranked = graph_rag.rank_communities(groups, "校园活动换场冲突ECDSA核验", limit=2)
        self.assertEqual(len(ranked), 2)
        self.assertEqual(ranked[0]["doc"], "d3")


if __name__ == "__main__":
    unittest.main()
