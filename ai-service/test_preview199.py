from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
import app
import portable
import store


class PreviewBoundary(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for mock in (patch.object(store, "ROOT", Path(folder.name)), patch.object(app, "PORTABLE", True)):
            mock.start()
            self.addCleanup(mock.stop)
        store.init()
        self.key = str(uuid4())
        with store.db() as db:
            for user, scope in (("alice", "personal"), ("bob", "personal"), ("alice", "demo")):
                db.execute("INSERT INTO doc(owner,scope,id,ext,version,state,body) VALUES(?,?,?,'md',1,'ready',?)",
                           (user, scope, self.key, b"sample"))
                for i in range(8):
                    text = f"{user}-{scope}-{i}"
                    db.execute("INSERT INTO chunk VALUES(?,?,?,1,?,?,?,?)",
                               (user, scope, self.key, str(uuid4()), text, "line", text))

    def test_same_document_id(self):
        for user, scope in (("alice", "personal"), ("bob", "personal"), ("alice", "demo")):
            hits = app.preview(self.key, user, scope)["sources"]
            self.assertEqual([f"{user}-{scope}-{i}" for i in range(8)], [x["text"] for x in hits])
            graph = app.graph(uid=user, scope=scope)
            self.assertEqual(6, len(graph["links"]))
            self.assertTrue(all(f"{user}-{scope}" in edge["target"] for edge in graph["edges"]))
            self.assertFalse(app.graph(q="nobody",uid=user,scope=scope)["nodes"])

    def test_missing_or_revoked(self):
        for user, scope, key in (("alice", "other", self.key), ("missing", "personal", self.key),
                                 ("alice", "personal", str(uuid4()))):
            with self.assertRaises(HTTPException) as error:
                app.preview(key, user, scope)
            self.assertEqual(404, error.exception.status_code)
        extract = portable.extract
        def revoke(*args):
            data = extract(*args)
            with store.db() as db:
                db.execute("UPDATE doc SET state='trash' WHERE id=?", (self.key,))
            return data
        with patch.object(portable, "extract", revoke), self.assertRaises(HTTPException) as error:
            app.preview(self.key, "alice", "personal")
        self.assertEqual(404, error.exception.status_code)
        self.assertFalse(app.graph(uid="alice",scope="personal")["nodes"])
