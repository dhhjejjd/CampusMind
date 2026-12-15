import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
from fastapi.testclient import TestClient

import app
import store


class DocumentEndpoints(unittest.TestCase):
    def test_content_lifecycle_and_isolation(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(store, "ROOT", Path(folder)):
            # Isolate API/storage tests from the separately tested campus identity endpoint.
            app.app.dependency_overrides[app.owner] = lambda uid: uid
            try:
                with TestClient(app.app) as client:
                    key = str(uuid4())
                    path = "/users/alice/scopes/course/documents/" + key
                    first = client.put(path + "?format=md", content=b"# draft")
                    self.assertEqual(first.status_code, 202)
                    repeat = client.put(path + "?format=md", content=b"# draft")
                    self.assertEqual(first.json(), repeat.json())
                    second = client.put(path + "?format=md", content=b"# published")
                    self.assertEqual(second.json()["version"], first.json()["version"] + 1)
                    download = client.get(path + "/content")
                    self.assertEqual(download.content, b"# published")
                    self.assertIn("no-store", download.headers["Cache-Control"])
                    for other in (path.replace("alice", "bob"), path.replace("course", "other")):
                        self.assertEqual(client.get(other + "/content").status_code, 404)
                    self.assertEqual(client.delete(path).status_code, 202)
                    self.assertEqual(client.get(path + "/content").status_code, 404)
                    with store.db() as db:
                        self.assertEqual(db.execute("SELECT COUNT(*) FROM job").fetchone()[0], 3)
            finally:
                app.app.dependency_overrides.pop(app.owner, None)

    def test_optimistic_version_and_retry(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(store,"ROOT",Path(folder)):
            app.app.dependency_overrides[app.owner]=lambda uid:uid
            self.addCleanup(app.app.dependency_overrides.pop,app.owner)
            with TestClient(app.app) as client:
                key=str(uuid4())
                path="/users/alice/scopes/course/documents/"+key
                def upload(version,body):
                    return client.put(path+"?format=md&expectedVersion="+str(version),content=body)
                self.assertEqual(upload(0,b"original").status_code,202)
                result=upload(1,b"updated").json()
                self.assertEqual(result["version"],2)
                self.assertEqual(upload(1,b"stale").status_code,409)
                self.assertEqual(client.delete(path+"?expectedVersion=1").status_code,409)
                retry=path+"/retry?expectedVersion=2"
                self.assertEqual(client.post(retry).status_code,409)
                with store.db() as c:
                    c.execute("UPDATE doc SET state='failed'")
                    c.execute("UPDATE job SET sent=2")
                self.assertFalse(store.due(result["job"]))
                for p in [retry.replace("alice","bob"),retry.replace("course","personal")]:
                    self.assertEqual(client.post(p).status_code,404)
                r=client.post(retry)
                self.assertEqual(r.status_code,202)
                self.assertEqual(r.json()["version"],3)
                self.assertTrue(store.due(r.json()["job"]))
                self.assertEqual(client.post(retry).status_code,409)
                self.assertEqual(client.get(path+"/content").content,b"updated")
                self.assertEqual(client.delete(path+"?expectedVersion=3").status_code,202)
                self.assertEqual(upload(3,b"stale").status_code,409)
                self.assertEqual(client.get(path+"/content").status_code,404)

    def test_two_writers_only_one_update(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        with tempfile.TemporaryDirectory() as folder, patch.object(store,"ROOT",Path(folder)):
            store.init()
            key=("alice","course",str(uuid4()))
            store.enqueue(*key,"txt",b"first",expected=0)
            gate=Barrier(2)
            def submit(body):
                gate.wait(timeout=5)
                try:return store.enqueue(*key,"txt",body,expected=1)["version"]
                except store.VersionConflict:return -1
            with ThreadPoolExecutor(max_workers=2) as workers:
                self.assertEqual(sorted(workers.map(submit,[b"second",b"third"])),[-1,2])
            with store.db() as c:
                self.assertEqual(c.execute("SELECT count(*) FROM job WHERE version=2").fetchone()[0],1)
                c.execute("UPDATE job SET next_attempt=unixepoch()+100 WHERE version=2")
                job=c.execute("SELECT id FROM job WHERE version=2").fetchone()[0]
            self.assertFalse(store.due(job))
