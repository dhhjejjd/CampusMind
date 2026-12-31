import base64
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid

import content
import store

class ManifestTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx=patch.object(store,"ROOT",Path(tmp.name));ctx.start();self.addCleanup(ctx.stop)
        store.init()

    def test_init_creates_document_metadata_table(self):
        with store.db() as c:
            tables={row["name"] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual(c.execute("PRAGMA secure_delete").fetchone()[0],1)
        self.assertIn("doc_meta",tables)

    def test_change_visibility_and_atomic_outbox(self):
        for owner in ("a","b"):store.enqueue(owner,"s","d","txt",b"first")
        with store.db() as c:c.execute("UPDATE doc SET state='ready'")
        self.assertEqual(store.ready("a","s"),{"d":1})
        self.assertEqual(store.enqueue("a","s","d","txt",b"second")["version"],2)
        self.assertFalse(store.ready("a","s"))
        self.assertFalse(store.ready("a","other"))
        self.assertEqual(store.ready("b","s"),{"d":1})
        store.enqueue("a","s","d","",None)
        with store.db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM job").fetchone()[0],4)
            self.assertIsNone(c.execute("SELECT body FROM doc WHERE owner='a'").fetchone()[0])

    def test_identical_retry_reuses_pending_job(self):
        event=store.enqueue("a","course","d","md",b"body")
        self.assertEqual(event,store.enqueue("a","course","d","md",b"body"))

    def test_concurrent_document_versions(self):
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            versions=list(pool.map(lambda n:store.enqueue("a","s","d","txt",str(n).encode())["version"],range(12)))
        self.assertEqual(sorted(versions),list(range(1,13)))

    def test_headings_overlap_and_provenance(self):
        rows=list(content.chunks("md",b"# Root\n## Child\nabcdefghij",6,2))
        self.assertEqual(rows[-2:],[
            {"text":"abcdef","heading":"Root / Child","location":"第3段"},
            {"text":"efghij","heading":"Root / Child","location":"第3段"}])
        self.assertEqual(next(content.chunks("txt","开场".encode()))["location"],"第1段")

    def test_office_and_pdf_locations(self):
        from docx import Document
        from openpyxl import Workbook
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
        stream=io.BytesIO();doc=Document();doc.add_heading("实验",1);doc.add_paragraph("真实段落");doc.save(stream)
        self.assertEqual(list(content.chunks("docx",stream.getvalue()))[-1]["heading"],"实验")
        stream=io.BytesIO();book=Workbook();book.active.append(["报名","场地"]);book.save(stream)
        self.assertIn("第1行",next(content.chunks("xlsx",stream.getvalue()))["location"])
        stream=io.BytesIO();pdf=PdfWriter();page=pdf.add_blank_page(300,300)
        font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")})
        page[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):font})})
        text=DecodedStreamObject();text.set_data(b"BT /F1 12 Tf 10 100 Td (campus) Tj ET")
        page[NameObject("/Contents")]=pdf._add_object(text);pdf.write(stream)
        self.assertEqual(next(content.chunks("pdf",stream.getvalue()))["location"],"第1页")

    def test_bm25_rrf(self):
        store.enqueue("a","s","d","txt",b"source")
        with store.db() as c:
            table=store.lexical_table("a","s")
            c.executemany(f"INSERT INTO {table} VALUES(?,?,?)",[("1","d","library"),("2","d","场 馆 体 育 场")])
            self.assertEqual(store.sparse_search(c,"a","s","场馆"),["2"])
        self.assertEqual(content.rrf(["1","2"],["2"]),["2","1"])

    def test_encryption_bound_to_subject_and_reference(self):
        import face
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        key=os.urandom(32);nonce,cipher=face.encrypted("alice","rev1",b"synthetic",key)
        self.assertEqual(AESGCM(key).decrypt(nonce,cipher,b"alice|rev1"),b"synthetic")
        from cryptography.exceptions import InvalidTag
        with self.assertRaises(InvalidTag):AESGCM(key).decrypt(nonce,cipher,b"bob|rev1")
        self.assertNotEqual(nonce,face.encrypted("alice","rev1",b"synthetic",key)[0])

    def test_authenticated_http_boundary(self):
        from fastapi.testclient import TestClient
        import app
        token="not-a-real-token"
        import httpx
        # Only the campus identity transport is substituted for these read-only requests.
        created=[]
        class IdClient:
            def __init__(self,**kw):
                self.calls=0
                self.closed=0
                created.append(self)
            async def get(self,url,headers):
                self.calls+=1
                self_token=headers["Authorization"]
                assert self_token=="Bearer "+token
                return httpx.Response(200,json={"user":"alice"},request=httpx.Request("GET",url))
            async def aclose(self):
                self.closed+=1
        with tempfile.TemporaryDirectory() as folder, patch.object(store,"ROOT",Path(folder)), patch.object(app.httpx,"AsyncClient",IdClient):
            with TestClient(app.app) as client:
                target="/users/bob/scopes/course/documents/"+str(uuid.uuid4())
                headers={"Authorization":"Bearer "+token}
                self.assertEqual(client.get(target,headers=headers).status_code,403)
                self.assertEqual(client.get("/users/bob/face",headers=headers).status_code,403)
                self.assertEqual(client.get("/users/alice/face").status_code,401)
                self.assertEqual(client.get(target.replace("/bob/","/alice/"),headers=headers).status_code,404)
                self.assertEqual(len(created),1)
                self.assertEqual(created[0].calls,3)
                self.assertEqual(created[0].closed,0)
            self.assertEqual(created[0].closed,1)

    def test_identity_failure_logs_safe_context(self):
        from fastapi.testclient import TestClient
        import app
        token="sentinel-bearer-token"
        secret="sentinel-upstream-secret"
        injected=type("Injected\nLogLine",(RuntimeError,),{})
        created=[]
        class FailingClient:
            def __init__(self,**kw):
                self.closed=0
                created.append(self)
            async def get(self,url,headers):
                raise injected(secret+" Authorization: Bearer "+token)
            async def aclose(self):
                self.closed+=1
        with tempfile.TemporaryDirectory() as folder, patch.object(store,"ROOT",Path(folder)), patch.object(app.httpx,"AsyncClient",FailingClient):
            with self.assertLogs("campus.ai",level="ERROR") as captured:
                with TestClient(app.app) as client:
                    response=client.get("/users/alice/face",headers={"Authorization":"Bearer "+token})
                    request_id=response.headers["X-Request-ID"]
            self.assertEqual(response.status_code,503)
            self.assertEqual(response.json(),{"detail":"dependency unavailable"})
            self.assertNotIn(secret,response.text)
            self.assertNotIn(token,response.text)
            log="\n".join(captured.output)
            self.assertIn("request_id="+request_id,log)
            self.assertIn("method=GET",log)
            self.assertIn("route=/users/{uid}/face",log)
            self.assertIn("stage=request",log)
            self.assertIn("exception=Injected?LogLine",log)
            self.assertIn("test_core.py:",log)
            self.assertNotIn("Injected\nLogLine",log)
            for forbidden in (secret,token,"Authorization","/users/alice/"):
                self.assertNotIn(forbidden,log)
            self.assertEqual(created[0].closed,1)

    def test_stream_failure_logs_same_request_id_without_secret(self):
        from fastapi.testclient import TestClient
        import app
        import knowledge
        token="sentinel-stream-token"
        secret="sentinel-stream-secret"
        app.app.dependency_overrides[app.owner]=lambda uid:uid
        try:
            with tempfile.TemporaryDirectory() as folder, patch.object(store,"ROOT",Path(folder)), patch.object(app,"PORTABLE",False), patch.object(knowledge,"retrieve",side_effect=RuntimeError(secret)):
                with self.assertLogs("campus.ai",level="ERROR") as captured:
                    with TestClient(app.app) as client:
                        response=client.post("/users/alice/scopes/course/ask/stream",headers={"Authorization":"Bearer "+token},json={"question":"synthetic"})
                        request_id=response.headers["X-Request-ID"]
                self.assertEqual(response.status_code,200)
                events=[json.loads(line) for line in response.text.splitlines()]
                self.assertEqual(events[-1]["type"],"error")
                self.assertNotIn(secret,response.text)
                log="\n".join(captured.output)
                self.assertIn("request_id="+request_id,log)
                self.assertIn("route=/users/{uid}/scopes/{scope}/ask/stream",log)
                self.assertIn("stage=stream",log)
                self.assertIn("exception=RuntimeError",log)
                self.assertIn("app.py:",log)
                for forbidden in (secret,token,"Authorization","/users/alice/"):
                    self.assertNotIn(forbidden,log)
        finally:
            app.app.dependency_overrides.pop(app.owner,None)




class FaceIsolationTests(unittest.TestCase):
    def test_portable_store_encrypts_vector_and_supports_revoke(self):
        import base64
        import face
        unit=[1/(512**.5)]*512
        env={"FACE_VAULT":tempfile.mkdtemp(),"FACE_THRESHOLD":"0.55","CAMPUS_LIBRARY_MODE":"portable",
             "FACE_AES_KEY":base64.b64encode(os.urandom(32)).decode("ascii")}
        try:
            with patch.dict(os.environ,env), patch.object(face,"feature",return_value=unit):
                self.assertTrue(face.enroll("alice",b"real-camera-fixture")["enrolled"])
                self.assertTrue(face.verify("alice",b"real-camera-fixture")["matched"])
                with self.assertRaises(face.Rejected):face.verify("bob",b"real-camera-fixture")
                self.assertFalse(face.erase("alice")["enrolled"])
                with self.assertRaises(face.Rejected):face.verify("alice",b"real-camera-fixture")
        finally:
            import shutil
            shutil.rmtree(env["FACE_VAULT"],ignore_errors=True)

    def test_verification_requires_current_subject_scope_and_ref(self):
        import face
        from contextlib import closing
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{"FACE_VAULT":folder,"FACE_THRESHOLD":"0.55"}):
            with closing(face.vault()) as db, db:
                db.execute("INSERT INTO faces VALUES(?,?,?,?)",("alice","current",b"a",b"b"))
            point=str(uuid.uuid5(uuid.NAMESPACE_URL,"campus.face/alice"))
            payload={"owner_uid":"alice","scope":"face","ref":"current"}
            hit={"id":point,"score":.8,"payload":payload}
            with patch.object(face,"feature",return_value=[.1]*512), patch.object(face.be,"nearest") as nearest:
                nearest.return_value=[hit]
                self.assertTrue(face.verify("alice",b"fixture")["matched"])
                for change in [{"owner_uid":"bob"},{"scope":"personal"},{"ref":"old"}]:
                    nearest.return_value=[dict(hit,payload={**payload,**change})]
                    self.assertFalse(face.verify("alice",b"fixture")["matched"])
                for change in [{"id":"other"},{"score":float("inf")},{"score":.3}]:
                    nearest.return_value=[{**hit,**change}]
                    self.assertFalse(face.verify("alice",b"fixture")["matched"])

    def test_worker_only_mode_blocks_face_preload_and_qdrant_enables_on_disk(self):
        import backends
        import face
        import httpx
        face.models.cache_clear()
        try:
            key = base64.b64encode(os.urandom(32)).decode("ascii")
            with patch.dict(os.environ, {"CAMPUS_WORKER_ONLY": "1", "FACE_AES_KEY": key}):
                self.assertFalse(face.configured())
                with self.assertRaisesRegex(RuntimeError, "worker mode"):
                    face.models()
        finally:
            face.models.cache_clear()

        puts = []
        class FakeQdrant:
            def get(self, path):
                return httpx.Response(404, request=httpx.Request("GET", "http://qdrant:6333" + path))
            def put(self, path, json):
                puts.append((path, json))
                return httpx.Response(200, json={"result": True}, request=httpx.Request("PUT", "http://qdrant:6333" + path))
            def request(self, method, path, **kwargs):
                return httpx.Response(200, json={"result": True}, request=httpx.Request(method, "http://qdrant:6333" + path))

        with patch.object(backends, "qclient", return_value=FakeQdrant()):
            backends.collection(backends.DOCS, 512)
        self.assertEqual(len(puts), 1)
        path, spec = puts[0]
        self.assertEqual(path, "/collections/" + backends.DOCS)
        self.assertIs(spec["vectors"]["on_disk"], True)
        self.assertIs(spec["on_disk_payload"], True)
        self.assertIs(spec["hnsw_config"]["on_disk"], True)

    def test_erase_removes_qdrant_vector_even_when_faces_row_missing(self):
        import face
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"FACE_VAULT": folder, "CAMPUS_LIBRARY_MODE": ""}):
            self.assertFalse(face.status("alice")["enrolled"])
            with patch.object(face.be, "remove") as remove:
                self.assertEqual(face.erase("alice"), {"enrolled": False})
                remove.assert_called_once_with(face.be.FACES, face.be.filters("alice", "face"))

    def test_enroll_omits_raw_photo_by_default_and_honors_opt_in(self):
        import face
        from contextlib import closing
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        unit = [1 / (512 ** 0.5)] * 512
        key = os.urandom(32)
        raw_jpeg = b"\xff\xd8\xff\xe0" + b"synthetic-face-jpeg-payload" * 64 + b"\xff\xd9"
        base_env = {
            "FACE_THRESHOLD": "0.55",
            "CAMPUS_LIBRARY_MODE": "portable",
            "FACE_AES_KEY": base64.b64encode(key).decode("ascii"),
        }
        with tempfile.TemporaryDirectory() as folder, patch.object(face, "feature", return_value=unit):
            with patch.dict(os.environ, {**base_env, "FACE_VAULT": folder}, clear=False):
                os.environ.pop("FACE_RETAIN_RAW_PHOTO", None)
                self.assertTrue(face.enroll("carol", raw_jpeg)["enrolled"])
                os.environ["FACE_RETAIN_RAW_PHOTO"] = "0"
                self.assertTrue(face.enroll("alice", raw_jpeg)["enrolled"])
                with closing(face.vault()) as db:
                    for uid in ("carol", "alice"):
                        ref, nonce, cipher = db.execute("SELECT ref,nonce,cipher FROM faces WHERE uid=?", (uid,)).fetchone()
                        self.assertEqual(AESGCM(key).decrypt(nonce, cipher, f"{uid}|{ref}".encode()), b"")
                        self.assertEqual(len(cipher), 16)
                db_bytes = (Path(folder) / "faces.db").read_bytes()
                self.assertNotIn(raw_jpeg, db_bytes)
                self.assertNotIn(b"synthetic-face-jpeg-payload", db_bytes)
                self.assertTrue(face.verify("alice", raw_jpeg)["matched"])
            with patch.dict(os.environ, {**base_env, "FACE_VAULT": folder, "FACE_RETAIN_RAW_PHOTO": "1"}, clear=False):
                self.assertTrue(face.enroll("bob", raw_jpeg)["enrolled"])
                with closing(face.vault()) as db:
                    ref, nonce, cipher = db.execute("SELECT ref,nonce,cipher FROM faces WHERE uid=?", ("bob",)).fetchone()
                    self.assertEqual(AESGCM(key).decrypt(nonce, cipher, f"bob|{ref}".encode()), raw_jpeg)

if __name__=="__main__":unittest.main()
