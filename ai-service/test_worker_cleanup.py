"""Retry and rollback tests use a real SQLite outbox with a controlled clock."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

import backends
import graph_rag
import knowledge
import portable
import store
import worker


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        folder = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.stack.enter_context(patch.object(store, "ROOT", Path(folder)))
        self.now = 10_000
        real_db = store.db

        @contextmanager
        def clock_db():
            with real_db() as db:
                db.create_function("unixepoch", 0, lambda: self.now)
                yield db

        self.stack.enter_context(patch.object(store, "db", clock_db))
        store.init()
        self.key = ("synthetic-user", "course", "synthetic-document")
        self.job = store.enqueue(*self.key, "txt", b"first version")["job"]

    def row(self):
        with store.db() as db:
            return db.execute("SELECT * FROM job WHERE id=?", (self.job,)).fetchone()

    def test_migration_keeps_legacy_pending_cleanup_and_is_idempotent(self):
        with store.db() as db:
            db.execute("ALTER TABLE job DROP COLUMN cleanup_tries")
            db.execute("UPDATE job SET sent=2,tries=4,cleanup_pending=1,cleanup_epoch=7")
        store.init()
        store.init()
        self.assertEqual(store.cleanup_epoch(self.job), (True, 7))
        self.assertEqual(self.row()["cleanup_tries"], 0)
        self.assertTrue(store.due(self.job))
        self.assertFalse(store.due(self.job, dispatched_only=True))
        messages = []
        worker.publish(messages.append)
        worker.publish(messages.append)
        self.assertEqual(messages, [self.job])
        row = self.row()
        self.assertEqual((row["tries"], row["cleanup_tries"], row["sent"]), (4, 1, 1))

    def test_graph_failure_and_failed_rollback_survive_new_ready_version(self):
        other = ("other", self.key[1], self.key[2], 1)
        old, current = (*self.key, 1), (*self.key, 2)
        vectors, nodes = {other}, {other}
        self.stack.enter_context(patch.object(backends, "encoder", return_value=Mock(
            get_sentence_embedding_dimension=lambda: 2)))
        self.stack.enter_context(patch.object(backends, "encode", side_effect=lambda xs: [[1., 0.]] * len(xs)))
        self.stack.enter_context(patch.object(backends, "collection"))
        self.stack.enter_context(patch.object(backends, "qclient", return_value=Mock(
            get=lambda path: Mock(status_code=200))))
        self.stack.enter_context(patch.object(graph_rag, "prune"))
        cleanup = []

        def put(_, rows):
            for row in rows:
                vectors.add(tuple(row["payload"][k] for k in ("owner_uid", "scope", "doc", "version")))

        def index(owner, scope, doc, version, rows):
            nodes.add((owner, scope, doc, version))
            if version == 1:
                raise RuntimeError("graph write interrupted")

        def remove(_, where):
            # Simulate late external writes that are missed by the new version's broad prune.
            if any("range" in field for field in where["must"]):
                return
            matching = {field["key"]: field["match"]["value"] for field in where["must"]}
            key = tuple(matching[k] for k in ("owner_uid", "scope", "doc", "version"))
            cleanup.append((store.cleanup_epoch(self.job), key))
            if len(cleanup) == 1:
                raise RuntimeError("vector cleanup failed")
            vectors.discard(key)

        def discard(*key):
            if len(cleanup) == 1:
                raise RuntimeError("graph cleanup failed")
            nodes.discard(key)

        for module, fn in ((backends, put), (backends, remove), (graph_rag, index), (graph_rag, discard)):
            self.stack.enter_context(patch.object(module, fn.__name__, side_effect=fn))
        with self.assertRaisesRegex(RuntimeError, "index rollback failed"):
            knowledge.process(self.job)
        self.assertEqual(cleanup, [((True, 1), old)])
        store.init()
        self.assertEqual(store.cleanup_epoch(self.job), (True, 1))
        replacement = store.enqueue(*self.key, "txt", b"next version", expected=1)
        knowledge.process(replacement["job"])
        self.assertEqual(store.ready(*self.key[:2]), {self.key[2]: 2})
        for backend in (vectors, nodes):
            self.assertEqual(backend, {old, current, other})
        knowledge.process(self.job)
        knowledge.process(self.job)
        self.assertEqual(cleanup, [((True, 1), old)] * 2)
        self.assertEqual(store.cleanup_epoch(self.job), (False, 1))
        self.assertEqual(store.ready(*self.key[:2]), {self.key[2]: 2})
        for backend in (vectors, nodes):
            self.assertEqual(backend, {current, other})
        self.assertTrue(store.finish_job(self.job))

    def test_compensation_exhaustion_has_one_durable_audit_and_no_redelivery(self):
        messages = []
        worker.publish(messages.append)
        store.mark_cleanup(self.job)
        for attempt in range(1, 5):
            store.fail_job(self.job)
            row = self.row()
            self.assertEqual(row["tries"], attempt)
            if attempt < 4:
                self.assertEqual(row["cleanup_tries"], 0)
                self.now = row["next_attempt"]
                worker.publish(messages.append)
        with store.db() as db:
            self.assertEqual(db.execute("SELECT state FROM doc").fetchone()[0], "failed")
        self.assertEqual(len(messages), 4)
        for attempt in range(1, 13):
            row = self.row()
            self.assertEqual((row["cleanup_tries"], row["tries"]), (attempt, 4))
            self.assertEqual(row["next_attempt"] - self.now, min(3600, 2 ** attempt))
            self.assertFalse(store.due(self.job))
            self.now = row["next_attempt"] - 1
            worker.publish(messages.append)
            store.fail_job(self.job)
            self.assertEqual(len(messages), 3 + attempt)
            self.now += 1
            worker.publish(messages.append)
            self.assertEqual(messages[-1], self.job)
            self.assertEqual(len(messages), 4 + attempt)
            with patch.object(knowledge, "_rollback_index", side_effect=RuntimeError("still offline")), \
                    patch.object(graph_rag, "index") as write:
                with self.assertRaisesRegex(RuntimeError, "still offline"):
                    knowledge.process(self.job)
                write.assert_not_called()
            store.fail_job(self.job)

        self.now += 100_000
        store.init()
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(store.fail_job, [self.job] * 8))
        self.assertFalse(store.due(self.job))
        self.assertFalse(store.finish_job(self.job))
        self.assertFalse(store.clear_cleanup(self.job, 1))
        self.assertIsNone(store.mark_cleanup(self.job))
        with patch.object(knowledge, "_rollback_index") as rollback:
            knowledge.process(self.job)
            rollback.assert_not_called()
        worker.publish(messages.append)
        self.assertEqual(len(messages), 16)
        row = self.row()
        self.assertEqual((row["sent"], row["cleanup_pending"], row["cleanup_tries"]), (3, 1, 12))
        with store.db() as db:
            audit = db.execute("SELECT * FROM audit WHERE operation='cleanup_dead_letter'").fetchall()
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["request_id"], self.job)
        self.assertNotIn(self.key[0], str(tuple(audit[0])))
        self.assertNotIn(self.key[2], str(tuple(audit[0])))
        other = store.enqueue("other", "course", "doc", "txt", b"independent job")
        worker.publish(messages.append)
        self.assertEqual(messages[16:], [other["job"]])

    def test_user_retry_preserves_legacy_cleanup_and_never_reindexes_failed_version(self):
        store.mark_cleanup(self.job)
        with store.db() as db:
            db.execute("UPDATE doc SET state='failed'")
            db.execute("UPDATE job SET tries=4,sent=2")
        next_job = store.retry(*self.key, expected=1)
        self.assertEqual(store.cleanup_epoch(self.job), (True, 1))
        messages = []
        worker.publish(messages.append)
        self.assertEqual(messages, [self.job, next_job["job"]])
        with patch.object(knowledge, "_rollback_index") as rollback, patch.object(graph_rag, "index") as write:
            knowledge.process(self.job)
        rollback.assert_called_once_with(*self.key, 1, graph_started=True)
        write.assert_not_called()
        self.assertTrue(store.finish_job(self.job))
        self.assertTrue(store.due(next_job["job"]))

    def test_cleanup_for_current_terminal_version_does_not_retry_index(self):
        store.mark_cleanup(self.job)
        with store.db() as db:
            db.execute("UPDATE doc SET state='failed'")
            db.execute("UPDATE job SET sent=2,tries=4")
        worker.publish(lambda job: None)
        with patch.object(knowledge, "_rollback_index") as rollback, patch.object(backends, "encoder") as encode:
            knowledge.process(self.job)
        rollback.assert_called_once_with(*self.key, 1, graph_started=True)
        encode.assert_not_called()
        self.assertTrue(store.finish_job(self.job))
        with store.db() as db:
            self.assertEqual(db.execute("SELECT state FROM doc").fetchone()[0], "failed")

    def test_finish_race_and_failed_broker_confirm_cannot_reset_retry_budget(self):
        store.mark_cleanup(self.job)
        self.assertFalse(store.finish_job(self.job))
        self.now = self.row()["next_attempt"]
        with self.assertRaisesRegex(ConnectionError, "confirm"):
            worker.publish(Mock(side_effect=ConnectionError("confirm")))
        self.assertEqual(self.row()["cleanup_tries"], 1)
        for _ in range(12):
            worker.publish(lambda job: None)
            self.assertFalse(store.finish_job(self.job))
            self.now = self.row()["next_attempt"]
        self.assertEqual(self.row()["sent"], 3)
        self.assertFalse(store.due(self.job))

    def test_portable_worker_skips_failed_cleanup_on_shared_manifest(self):
        store.mark_cleanup(self.job)
        with store.db() as db:
            db.execute("UPDATE job SET sent=3,cleanup_tries=12")
        waiting = store.enqueue("another", "course", "doc", "txt", b"cleanup")
        store.mark_cleanup(waiting["job"])
        visible = store.enqueue("another", "course", "other", "txt", b"processable")
        stop = Mock()
        stop.is_set.side_effect = [False, True]
        with patch.object(portable, "index") as index:
            portable.worker(stop)
        index.assert_called_once()
        self.assertEqual(index.call_args.args[0]["id"], visible["job"])

    def test_audit_write_failure_rolls_back_dead_letter_transition(self):
        store.mark_cleanup(self.job)
        with store.db() as db:
            db.execute("UPDATE job SET sent=2,tries=4,cleanup_tries=12")
            db.execute("CREATE TRIGGER reject_audit BEFORE INSERT ON audit BEGIN "
                       "SELECT RAISE(ABORT, 'audit offline'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "audit offline"):
            worker.publish(self.fail)
        self.assertEqual(self.row()["sent"], 2)
        with store.db() as db:
            db.execute("DROP TRIGGER reject_audit")
        worker.publish(self.fail)
        self.assertEqual(self.row()["sent"], 3)


if __name__ == "__main__":
    unittest.main()
