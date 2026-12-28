"""Offline regressions for bounded indexing locks, clause reads and evidence budgets."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import graph_rag
import knowledge
import store


class JobLockTests(unittest.TestCase):
    def test_waiter_keeps_shared_lock_alive_and_other_jobs_can_progress(self):
        job = "shared-index-job"
        entered = threading.Event()
        release = threading.Event()

        def wait_for_release():
            with knowledge._job_lock(job):
                entered.set()
                self.assertTrue(release.wait(10))

        def unrelated():
            with knowledge._job_lock("independent-job"):
                return True

        with ThreadPoolExecutor(max_workers=2) as pool:
            try:
                with knowledge._job_lock(job):
                    waiter = pool.submit(wait_for_release)
                    self.assertTrue(pool.submit(unrelated).result(timeout=5))
                    deadline = time.monotonic() + 5
                    while True:
                        with knowledge._JOB_LOCKS_GUARD:
                            entry = knowledge._JOB_LOCKS[job]
                            if entry.refs == 2:
                                break
                        self.assertLess(time.monotonic(), deadline, "waiter not registered")
                        time.sleep(0.001)
                    self.assertFalse(entered.is_set())
                self.assertTrue(entered.wait(5))
                with knowledge._JOB_LOCKS_GUARD:
                    self.assertIs(knowledge._JOB_LOCKS[job], entry)
                    self.assertEqual(entry.refs, 1)
            finally:
                release.set()
            waiter.result(timeout=5)
        self.assertNotIn(job, knowledge._JOB_LOCKS)
        self.assertNotIn("independent-job", knowledge._JOB_LOCKS)

    def test_process_releases_distinct_jobs_on_success_and_failure(self):
        jobs = [f"index-job-{i}" for i in range(256)]

        def run(job):
            with self.assertRaisesRegex(RuntimeError, "index failed"):
                knowledge.process(job)

        with patch.object(knowledge, "_process", side_effect=RuntimeError("index failed")), \
                ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(run, jobs))
        with patch.object(knowledge, "_process", return_value="ok"):
            self.assertEqual(knowledge.process(jobs[0]), "ok")
        self.assertTrue(set(jobs).isdisjoint(knowledge._JOB_LOCKS))


class SourceClauseTests(unittest.TestCase):
    def test_batch_limit_preserves_tenant_scope_version_and_deduplication(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row
            db.execute("CREATE TABLE chunk (id TEXT, owner TEXT, scope TEXT, doc TEXT, "
                       "version INTEGER, heading TEXT, text TEXT)")
            ids = [f"key-{i:04}" for i in range(1005)]
            denied = {0, 499, 500, 999, 1000, 1004}
            rows = [(key, "alice", "course", "policy", 2, "heading", key) for key in ids]
            for i in denied:
                fields = list(rows[i])
                field, value = [(1, "bob"), (2, "private"), (4, 1)][i % 3]
                fields[field] = value
                rows[i] = tuple(fields)
            db.executemany("INSERT INTO chunk VALUES (?,?,?,?,?,?,?)", rows)
            db.commit()
            db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 502)
            reads = []
            db.set_trace_callback(lambda sql: reads.append(sql) if sql.startswith("SELECT") else None)
            params = dict(o="alice", s="course", versions={"policy": 2})
            edges = [dict(chunk=key) for key in [*ids, *ids[:10]]]
            with patch.object(store, "db", return_value=db):
                actual = graph_rag._source_clauses(params, edges)
            self.assertEqual(len(reads), 3)
            self.assertEqual(set(actual), {key for i, key in enumerate(ids) if i not in denied})
            for key, clause in actual.items():
                self.assertEqual(clause, dict(clauseId=key, docId="policy", heading="heading", text=key))

    def test_second_batch_reads_the_original_publication_snapshot(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(store, "ROOT", Path(folder)):
            store.init()
            with store.db() as db:
                db.executemany("INSERT INTO chunk VALUES ('alice','course','policy',2,?,?,'','')",
                               [(key, "original") for key in ("000", "500")])

            reads = []
            open_database = store.db

            def change_version(sql):
                if sql.startswith("SELECT"):
                    reads.append(sql)
                    if len(reads) == 2:
                        with open_database() as writer:
                            writer.execute("UPDATE chunk SET version=3, text='new' WHERE id='500'")

            params = dict(o="alice", s="course", versions={"policy": 2})
            edges = [dict(chunk=f"{i:03}") for i in range(501)]
            with store.db() as reader:
                reader.set_trace_callback(change_version)
                with patch.object(store, "db", return_value=reader):
                    actual = graph_rag._source_clauses(params, edges)
            self.assertEqual(actual["500"]["text"], "original")
            with store.db() as db:
                self.assertEqual(db.execute("SELECT version FROM chunk WHERE id='500'").fetchone()[0], 3)

    def test_empty_input_never_opens_the_database(self):
        with patch.object(store, "db") as db:
            self.assertEqual(graph_rag._source_clauses({}, []), {})
            db.assert_not_called()


class BridgeBudgetTests(unittest.TestCase):
    @staticmethod
    def keep(ids, paths, limit):
        graph = {"evidenceChains": [{"path": list(p), "clauseId": p[-1]} for p in paths]}
        return knowledge._keep_bridges(list(ids), graph, limit)

    def test_top_three_keep_two_unique_bridges_in_rank_order(self):
        # The graph order differs from the reranker's order. A repeated path
        # cannot consume the second bridge slot, nor may a fourth hit take one.
        result = self.keep("abcdefxyz", ["zd", "zc", "yb", "xa", "xa"], 6)
        self.assertEqual(result, list("abcdxy"))
        self.assertEqual(self.keep("abcdefxyz", ["xc", "yc"], 6), list("abcdxy"))

    def test_existing_bridge_and_both_endpoints_survive(self):
        self.assertEqual(self.keep("abcdefx", ["fa", "xb"], 6), list("abcdfx"))
        self.assertEqual(self.keep("abcdefx", ["fa", "fb", "xc"], 6), list("abcdfx"))
        self.assertEqual(self.keep("abcdef", ["xa", "ba", "zd"], 6), list("abcdef"))

    def test_small_budgets_never_keep_a_bridge_without_its_hit(self):
        for limit, expected in [(-1, ""), (0, ""), (1, "a"), (2, "ax"), (3, "abx"), (4, "abxy")]:
            with self.subTest(limit=limit):
                self.assertEqual(self.keep("abcxy", ["yb", "xa"], limit), list(expected))
        self.assertEqual(self.keep("abcx", ["xb"], 2), list("ab"))
        self.assertEqual(self.keep("abcx", ["xc"], 3), list("acx"))


if __name__ == "__main__":
    unittest.main()
