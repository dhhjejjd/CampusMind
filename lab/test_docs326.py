from pathlib import Path
import tempfile
import unittest

try:
    from lab.docs326 import ROOT, validate
except ModuleNotFoundError:
    from docs326 import ROOT, validate


ROWS = [
    ("V1", "[证据](../lab/evidence.py)", "实测", "仅在本地隔离测试中核对行为。"),
    ("V2", "[证据](../lab/evidence.py)", "合成", "仅在合成场景中核对流程。"),
    ("V3", "[证据](../lab/evidence.py)", "估算", "仅是一次模型估算。"),
    ("V4", "[证据](../lab/evidence.py)", "待验证", "当前待验证，尚不能声称用户收益。"),
    ("V5", "[证据](../lab/evidence.py)", "阻断", "缺少真实记录，不能形成结论。"),
]


def brief(rows=ROWS, boundaries=True):
    boundary = (
        "当前没有获准的真实机构成本、合同、收入或教学效果结论。"
        "合成、模拟和估算不能外推为真实用户效果。\n\n"
        if boundaries
        else ""
    )
    table = "\n".join(
        f"|{identifier}|问题|{evidence}|{status}|{conclusion}|"
        for identifier, evidence, status, conclusion in rows
    )
    return (
        "# 价值\n\n"
        + boundary
        + "## 证据状态登记\n\n"
        + "|编号|价值问题|现有证据|状态|可支持的结论|\n"
        + "|---|---|---|---|---|\n"
        + table
        + "\n"
    )


def repository(rows=ROWS, boundaries=True, index=None):
    folder = tempfile.TemporaryDirectory()
    root = Path(folder.name)
    (root / "docs").mkdir()
    (root / "competition").mkdir()
    (root / "lab").mkdir()
    (root / "lab" / "evidence.py").write_text("", encoding="utf-8")
    (root / "docs" / "INDEX.md").write_text(
        index
        if index is not None
        else "# 导航\n\n[价值](../competition/BUSINESS_VALUE.md)\n",
        encoding="utf-8",
    )
    (root / "competition" / "BUSINESS_VALUE.md").write_text(
        brief(rows, boundaries), encoding="utf-8"
    )
    return folder, root


class Docs326Tests(unittest.TestCase):
    def test_repository_documents_pass_and_cover_every_status(self):
        report = validate(ROOT)
        self.assertEqual(report["documents"], 2)
        self.assertGreaterEqual(report["local_links"], 20)
        self.assertEqual(
            set(report["status_counts"]),
            {"实测", "合成", "估算", "待验证", "阻断"},
        )
        self.assertTrue(all(report["status_counts"].values()))

    def test_local_links_resolve_and_external_or_anchor_links_are_ignored(self):
        index = (
            "# 导航\n\n"
            "[价值](../competition/BUSINESS_VALUE.md#证据状态登记)\n"
            "[网站](https://example.invalid/path)\n"
            "[本页](#导航)\n"
        )
        folder, root = repository(index=index)
        self.addCleanup(folder.cleanup)
        self.assertEqual(validate(root)["local_links"], 6)

    def test_missing_link_fails(self):
        folder, root = repository(index="[缺失](missing.md)\n")
        self.addCleanup(folder.cleanup)
        with self.assertRaisesRegex(ValueError, "missing local link"):
            validate(root)

    def test_link_cannot_escape_repository(self):
        folder, root = repository(index="[外部](../../outside.md)\n")
        self.addCleanup(folder.cleanup)
        (root.parent / "outside.md").write_text("outside", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "escapes repository"):
            validate(root)

    def test_missing_or_malformed_table_fails(self):
        folder, root = repository()
        self.addCleanup(folder.cleanup)
        path = root / "competition" / "BUSINESS_VALUE.md"
        path.write_text(
            "# 价值\n\n"
            "当前没有获准的真实机构成本、合同、收入或教学效果结论。"
            "合成、模拟和估算不能外推为真实用户效果。\n\n"
            "只有说明。",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "missing evidence status table"):
            validate(root)
        path.write_text(brief().replace("|---|---|---|---|---|", "|--|"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "separator"):
            validate(root)

    def test_unknown_duplicate_or_empty_status_fails(self):
        cases = [
            [("V1", "[证据](../lab/evidence.py)", "猜测定性", "仅在本地隔离测试中核对。")] + ROWS[1:],
            [ROWS[0], ROWS[0]] + ROWS[2:],
            [(ROWS[0][0], "", *ROWS[0][2:])] + ROWS[1:],
        ]
        for rows in cases:
            with self.subTest(rows=rows):
                folder, root = repository(rows=rows)
                self.addCleanup(folder.cleanup)
                with self.assertRaises(ValueError):
                    validate(root)

    def test_pending_evidence_cannot_be_promoted_to_a_real_effect(self):
        rows = list(ROWS)
        rows[3] = (
            "V4",
            "[证据](../lab/evidence.py)",
            "待验证",
            "已证明真实学习效果。",
        )
        folder, root = repository(rows=rows)
        self.addCleanup(folder.cleanup)
        with self.assertRaisesRegex(ValueError, "unsupported promotional claim"):
            validate(root)

    def test_conclusion_must_state_the_limit_of_its_status(self):
        rows = list(ROWS)
        rows[0] = (
            "V1",
            "[证据](../lab/evidence.py)",
            "实测",
            "可以代表真实生产容量。",
        )
        folder, root = repository(rows=rows)
        self.addCleanup(folder.cleanup)
        with self.assertRaisesRegex(ValueError, "exceeds evidence scope"):
            validate(root)

    def test_required_boundary_and_all_statuses_are_not_optional(self):
        folder, root = repository(boundaries=False)
        self.addCleanup(folder.cleanup)
        with self.assertRaisesRegex(ValueError, "missing evidence boundary"):
            validate(root)
        folder, root = repository(rows=ROWS[:-1])
        self.addCleanup(folder.cleanup)
        with self.assertRaisesRegex(ValueError, "missing evidence status"):
            validate(root)


if __name__ == "__main__":
    unittest.main()
