"""Self-service, one-to-one verification. The active reference lives in the isolated vault."""
import base64
import hashlib
import io
import os
import secrets
import sqlite3
import uuid
from contextlib import closing
from functools import lru_cache
from pathlib import Path

import numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image

import backends as be

class Rejected(ValueError):pass

def vault():
    directory=Path(os.getenv("FACE_VAULT","/vault"))
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    c=sqlite3.connect(directory/"faces.db",timeout=30)
    c.execute("PRAGMA secure_delete=ON")
    c.execute("CREATE TABLE IF NOT EXISTS faces(uid TEXT PRIMARY KEY,ref TEXT,nonce BLOB,cipher BLOB)")
    return c

def encrypted(uid,ref,raw,key):
    if len(key)!=32:raise RuntimeError("expected 256-bit vault key")
    nonce=secrets.token_bytes(12)
    return nonce,AESGCM(key).encrypt(nonce,raw,(uid+"|"+ref).encode())

@lru_cache
def models():
    import onnxruntime as ort
    from insightface.app import FaceAnalysis
    root=Path(os.getenv("FACE_MODELS","/models/insightface"))
    files=root/"models"/"buffalo_l"
    if not all((files/f).is_file() for f in ("det_10g.onnx","w600k_r50.onnx")):
        if os.getenv("FACE_ALLOW_MODEL_DOWNLOAD") != "1":
            raise RuntimeError("recognition weights unavailable")
    pad=Path(os.getenv("PAD_MODEL","/models/anti-spoof-mn3.onnx"))
    if hashlib.sha256(pad.read_bytes()).hexdigest()!=os.environ["PAD_SHA256"].lower():
        raise RuntimeError("PAD digest mismatch")
    face=FaceAnalysis(name="buffalo_l",root=str(root),allowed_modules=["detection","recognition"],providers=["CPUExecutionProvider"])
    face.prepare(ctx_id=-1,det_size=(640,640))
    if not all((files/f).is_file() for f in ("det_10g.onnx","w600k_r50.onnx")):
        raise RuntimeError("recognition weights unavailable after official download")
    return face,ort.InferenceSession(str(pad),providers=["CPUExecutionProvider"])

def configured():
    try:
        if len(base64.b64decode(os.environ["FACE_AES_KEY"],validate=True))!=32:
            return False
        models()
        return True
    except Exception:
        return False

def feature(raw):
    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in ("JPEG","PNG") or im.width*im.height>8_000_000 or min(im.size)<96:
            raise Rejected("invalid capture")
        rgb=np.asarray(im.convert("RGB"))
    face,pad=models()
    found=face.get(np.ascontiguousarray(rgb[:,:,::-1]))
    if len(found)!=1 or found[0].det_score<.7:raise Rejected("one clear face required")
    x1,y1,x2,y2=found[0].bbox.astype(int)
    crop=rgb[max(y1,0):min(y2,rgb.shape[0]),max(x1,0):min(x2,rgb.shape[1])]
    if min(crop.shape[:2])<72:raise Rejected("face too small")
    img=np.asarray(Image.fromarray(crop).resize((128,128),Image.Resampling.BILINEAR),dtype=np.float32)
    img=(img-np.array([151.2405,119.5950,107.8395],dtype=np.float32))/np.array([63.0105,56.4570,55.0035],dtype=np.float32)
    prob=pad.run(None,{pad.get_inputs()[0].name:img.transpose(2,0,1)[None]})[0].reshape(-1)
    threshold=float(os.getenv("PAD_THRESHOLD","0.95"))
    if not .5<threshold<=1 or len(prob)!=2 or not np.isfinite(prob).all() or not np.isclose(prob.sum(),1,atol=.01) or prob[0]<threshold:
        raise Rejected("liveness check not passed")
    vector=found[0].normed_embedding
    if vector.shape!=(512,) or not np.isfinite(vector).all():raise Rejected("invalid embedding")
    return vector.tolist()

def status(uid):
    with closing(vault()) as c:
        return {"enrolled":bool(c.execute("SELECT 1 FROM faces WHERE uid=?",(uid,)).fetchone())}

def enroll(uid,raw):
    vec=feature(raw)
    key=base64.b64decode(os.environ["FACE_AES_KEY"],validate=True)
    ref=str(uuid.uuid4())
    nonce,cipher=encrypted(uid,ref,raw,key)
    be.collection(be.FACES,512)
    with closing(vault()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM faces WHERE uid=?",(uid,)).fetchone():raise Rejected("already enrolled")
        # Stable point ID makes a retry overwrite any uncommitted vector.
        point=str(uuid.uuid5(uuid.NAMESPACE_URL,"campus.face/"+uid))
        be.put(be.FACES,[{"id":point,"vector":vec,"payload":{"owner_uid":uid,"scope":"face","ref":ref}}])
        c.execute("INSERT INTO faces VALUES(?,?,?,?)",(uid,ref,nonce,cipher))
    return {"enrolled":True}

def verify(uid,raw):
    vec=feature(raw)
    with closing(vault()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT ref FROM faces WHERE uid=?",(uid,)).fetchone()
        if not row:raise Rejected("no enrollment")
        hits=be.nearest(be.FACES,vec,be.filters(uid,"face",ref=row[0]),1)
        threshold=float(os.getenv("FACE_THRESHOLD","0.55"))
        if not 0<threshold<1:raise RuntimeError("invalid verification threshold")
        if not hits:
            return {"matched":False}
        hit=hits[0]
        payload=hit.get("payload") or {}
        score=hit.get("score")
        expected=str(uuid.uuid5(uuid.NAMESPACE_URL,"campus.face/"+uid))
        matched=(hit.get("id")==expected and payload.get("owner_uid")==uid
                 and payload.get("scope")=="face" and payload.get("ref")==row[0]
                 and type(score) in (int,float) and threshold<=score<=1.00001)
        return {"matched":matched}

def erase(uid):
    with closing(vault()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM faces WHERE uid=?",(uid,)).fetchone():
            be.remove(be.FACES,be.filters(uid,"face"))
            c.execute("DELETE FROM faces WHERE uid=?",(uid,))
    return {"enrolled":False}
