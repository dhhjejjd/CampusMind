"""Exercise the real local face path without printing credentials or biometric data.

This script uses the machine camera and the disposable account vault produced by
start-demo.ps1. It never writes a camera image to disk and reports only HTTP
outcomes, attempt counts, and pass/fail status.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import cv2
import httpx
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def camera(index: int):
    backend = cv2.CAP_DSHOW if os.name == "nt" else 0
    capture = cv2.VideoCapture(index, backend)
    if not capture.isOpened():
        raise RuntimeError("camera unavailable")
    return capture


def frame(capture) -> bytes:
    ok, image = capture.read()
    if not ok or image is None:
        raise RuntimeError("camera frame unavailable")
    encoded, jpeg = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    if not encoded:
        raise RuntimeError("camera frame encoding failed")
    return jpeg.tobytes()


def proof(private, challenge: str, photo: bytes) -> str:
    digest = hashlib.sha256(photo).digest()
    signed = b"campus-face-v1/" + challenge.encode("ascii") + b"/" + digest
    der = private.sign(signed, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    return b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))


def password_login(client: httpx.Client, uid: str, password: str) -> str:
    reply = client.post("/api/auth/login", data={"user": uid, "password": password})
    if reply.status_code != 200 or not reply.json().get("token"):
        raise RuntimeError(f"password login failed: HTTP {reply.status_code}")
    return reply.json()["token"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:18097")
    parser.add_argument("--accounts", required=True, type=Path)
    parser.add_argument("--uid", default="s001")
    parser.add_argument("--camera", default=0, type=int)
    parser.add_argument("--attempts", default=18, type=int)
    args = parser.parse_args()
    credentials = json.loads(args.accounts.read_text("utf-8"))
    password = credentials[args.uid]
    private = ec.generate_private_key(ec.SECP256R1())
    public = b64u(private.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo))
    headers = {"X-Face-Device": public}
    result = {"camera": True, "uid": args.uid}
    capture = camera(args.camera)
    try:
        for _ in range(4):
            frame(capture)
        with httpx.Client(base_url=args.base, timeout=90, trust_env=False) as client:
            token = password_login(client, args.uid, password)
            setup_proof = base64.b64encode(password.encode("utf-8")).decode("ascii")
            enroll = {"X-Consent": "face-enrollment-v1", "X-Setup-Proof": setup_proof, **headers}
            enrolled = False
            rejected = 0
            for _ in range(args.attempts):
                reply = client.post(
                    "/api/face/register", content=frame(capture),
                    headers={**enroll, "Authorization": "Bearer " + token, "Content-Type": "image/jpeg"},
                )
                if reply.status_code == 200 and reply.json().get("enrolled"):
                    enrolled = True
                    break
                if reply.status_code == 422:
                    rejected += 1
                    time.sleep(0.25)
                    continue
                raise RuntimeError(f"face enrollment failed: HTTP {reply.status_code}")
            result["enroll"] = {"ok": enrolled, "rejectedFrames": rejected}
            if not enrolled:
                return 2
            logout = client.post("/api/auth/logout", headers={"Authorization": "Bearer " + token})
            result["passwordLogout"] = logout.status_code == 200
            if not result["passwordLogout"]:
                raise RuntimeError(f"password logout failed: HTTP {logout.status_code}")
            face_token = None
            login_rejected = 0
            for _ in range(args.attempts):
                prepared = client.post("/api/face/prepare", headers=headers)
                state = prepared.json() if prepared.status_code == 200 else {}
                if state.get("state") != "ready" or not state.get("challenge"):
                    raise RuntimeError(f"face prepare failed: HTTP {prepared.status_code} state={state.get('state')}")
                photo = frame(capture)
                login = client.post(
                    "/api/face/login", content=photo,
                    headers={**headers, "X-Face-Challenge": state["challenge"],
                             "X-Face-Proof": proof(private, state["challenge"], photo),
                             "Content-Type": "image/jpeg"},
                )
                if login.status_code == 200 and login.json().get("data", {}).get("token"):
                    face_token = login.json()["data"]["token"]
                    break
                if login.status_code in (401, 422):
                    login_rejected += 1
                    time.sleep(0.25)
                    continue
                raise RuntimeError(f"face login failed: HTTP {login.status_code}")
            result["faceLogin"] = {"ok": bool(face_token), "rejectedFrames": login_rejected}
            if not face_token:
                return 3
            me = client.get("/api/auth/me", headers={"Authorization": "Bearer " + face_token})
            result["faceSessionUserMatches"] = me.status_code == 200 and me.json().get("user") == args.uid
            removed = client.delete("/api/face/manage", headers={"Authorization": "Bearer " + face_token})
            result["deleteEnrollment"] = removed.status_code == 200 and removed.json().get("enrolled") is False
            client.post("/api/auth/logout", headers={"Authorization": "Bearer " + face_token})
            after = client.post("/api/face/prepare", headers=headers)
            result["afterDelete"] = {"http": after.status_code, "state": after.json().get("state") if after.status_code == 200 else None}
            result["ok"] = (
                result["passwordLogout"] and result["faceLogin"]["ok"] and result["faceSessionUserMatches"]
                and result["deleteEnrollment"] and result["afterDelete"]["state"] == "setup"
            )
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result["ok"] else 4
    finally:
        capture.release()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
