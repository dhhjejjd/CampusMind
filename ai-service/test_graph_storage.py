"""Snapshot publication and application-scope regressions with no model dependencies."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

from graph_index import PolicyGraphIndex


def index_for(title="学习管理", scopes=("甲校", "乙校")):
    clauses = [dict(clauseId=k, docId=k, text="重修", heading=title, policyScope=label)
               for k, label in zip(("a", "b"), scopes)]
    facts = [dict(subject="重修", relation="核算", target="学分", docId=c["docId"],
                  clauseId=c["clauseId"], conditions=["按学期"], exceptions=["免修除外"],
                  effectiveYear=2025) for c in clauses]
    return PolicyGraphIndex(facts, clauses)


class GraphStorageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name) / "graph.sqlite"
        self.index = index_for()

    def test_scope_is_explicit_and_does_not_depend_on_title_punctuation(self):
        for heading in ("章程", "章程 | 规定", "章程·规定", "章程：规定"):
            with self.subTest(heading=heading):
                index = index_for(heading)
                result = index.search("乙校重修")
                self.assertEqual(result["evidence"][0]["clauseId"], "b")
        index = index_for()
        index.clauses["b"].pop("policyScope")
        index.clauses["b"]["heading"] = "乙校·规定"
        index.clauses["a"]["heading"] = "乙校 规定"
        self.assertEqual(index._graph_rank("乙校重修", {"a": 1, "b": 1}), ["a", "b"])

    def test_replace_observes_closed_complete_database_and_preserves_existing_target(self):
        replace = os.replace

        def inspect_before_replace(source, target):
            self.assertEqual(Path(source).parent, self.target.parent)
            self.assertEqual(target, self.target)
            self.assertFalse(self.target.exists())
            with closing(sqlite3.connect(source)) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
                facts = [json.loads(row[0]) for row in db.execute("SELECT data FROM fact ORDER BY id")]
                self.assertEqual(facts, self.index.triples)
                clauses = [json.loads(row[0]) for row in db.execute("SELECT data FROM clause ORDER BY id")]
                self.assertEqual(clauses, list(self.index.clauses.values()))
            replace(source, target)

        with patch("graph_index.os.replace", side_effect=inspect_before_replace) as promote:
            digest = self.index.to_sqlite(self.target)
            self.assertEqual(promote.call_count, 1)
        self.assertEqual(digest, hashlib.sha256(self.target.read_bytes()).hexdigest())
        with self.assertRaises(FileExistsError):
            index_for("其他规定").to_sqlite(self.target)
        self.assertEqual(hashlib.sha256(self.target.read_bytes()).hexdigest(), digest)
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])

    def test_transaction_open_and_replace_errors_leave_no_database_or_sidecars(self):
        for operation in ("sqlite3.connect", "_pack", "os.replace"):
            with self.subTest(operation=operation):
                with patch("graph_index." + operation, side_effect=OSError("disk failure")), \
                        self.assertRaisesRegex(OSError, "disk failure"):
                    self.index.to_sqlite(self.target)
                self.assertEqual(list(self.target.parent.iterdir()), [])
        self.index.to_sqlite(self.target)
        self.assertTrue(self.target.is_file())

    def test_external_target_created_while_building_wins(self):
        write = self.index._write_sqlite

        def competing_writer(path):
            write(path)
            self.target.write_bytes(b"previously-published")

        with patch.object(self.index, "_write_sqlite", side_effect=competing_writer), \
                self.assertRaises(FileExistsError):
            self.index.to_sqlite(self.target)
        self.assertEqual(self.target.read_bytes(), b"previously-published")
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])

    def test_published_snapshot_stays_readable_when_replacement_fails(self):
        self.index.to_sqlite(self.target)
        before = self.target.read_bytes()
        replacement = index_for("替换规定")
        with self.assertRaises(FileExistsError):
            replacement.to_sqlite(self.target)
        self.assertEqual(self.target.read_bytes(), before)
        with closing(sqlite3.connect(self.target)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])

    def test_two_simultaneous_builders_publish_one_complete_snapshot(self):
        barrier = Barrier(2)
        original = PolicyGraphIndex._write_sqlite

        def finish(index, path):
            original(index, path)
            barrier.wait(timeout=10)

        def publish(title):
            try:
                return index_for(title).to_sqlite(self.target)
            except FileExistsError:
                return None

        with patch.object(PolicyGraphIndex, "_write_sqlite", finish), ThreadPoolExecutor(2) as pool:
            results = list(pool.map(publish, ("one", "two")))
        self.assertCountEqual(results, [None, hashlib.sha256(self.target.read_bytes()).hexdigest()])
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])


if __name__ == "__main__":
    unittest.main()
