"""ASGI-facing biometric and OCR handlers with dependencies injected by app.py."""
import asyncio
import re
import time

from fastapi import HTTPException


async def extract_text(request, slots, body, run):
    import image_extract

    types = request.headers.getlist("content-type")
    media_type = types[0].split(";", 1)[0].strip().lower() if len(types) == 1 else ""
    if media_type not in image_extract.IMAGE_FORMATS:
        raise HTTPException(400, "unsupported image media type")
    if not slots.acquire(blocking=False):
        raise HTTPException(503, "OCR busy", headers={"Retry-After": "2"})
    try:
        deadline = time.monotonic() + image_extract.OCR_TIMEOUT
        try:
            data = await asyncio.wait_for(body(request, image_extract.MAX_BYTES), timeout=5)
        except HTTPException:
            raise HTTPException(400, "invalid image size") from None
        except asyncio.TimeoutError:
            raise HTTPException(400, "image upload timed out") from None
        text, engine = await run(image_extract.extract_text, data, media_type, deadline)
        return {"text": text, "engine": engine}
    except ValueError:
        raise HTTPException(400, "expected a readable image with 2 to 300 characters") from None
    except image_extract.OCRUnavailable:
        raise HTTPException(503, "OCR unavailable") from None
    finally:
        slots.release()


async def action(action_name, request, uid, body, slot, run):
    import face
    from PIL import UnidentifiedImageError

    if action_name == "enroll" and request.headers.get("X-Consent") != "face-enrollment-v1":
        raise HTTPException(422, "explicit enrollment consent required")
    data = await body(request, 3 * 1024 * 1024)
    try:
        with slot():
            result = await run(face.enroll if action_name == "enroll" else face.verify, uid, data)
        request.state.outcome = (
            "consent-v1" if action_name == "enroll" else "matched" if result["matched"] else "not-matched"
        )
        return result
    except (face.Rejected, UnidentifiedImageError):
        request.state.outcome = "rejected"
        raise HTTPException(422, "capture or enrollment rejected")


async def login_check(request, body, get_redis, slot, run):
    import hashlib
    import face
    import face_ticket
    from PIL import UnidentifiedImageError

    local_ticket = request.headers.get("X-Campus-Face-Ticket")
    if local_ticket is not None:
        uid = request.headers.get("X-Campus-Face-User", "")
        if not face_ticket.consume_local(uid, local_ticket):
            raise HTTPException(401)
    else:
        token = request.headers.get("Authorization", "")
        if not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", token):
            raise HTTPException(401)
        redis = await get_redis(request)
        uid = await redis.getdel("campus:face-login:" + hashlib.sha256(token[7:].encode()).hexdigest())
        if not uid:
            raise HTTPException(401)
        uid = uid.decode()
    request.state.uid = uid
    photo = await body(request, 3 * 1024 * 1024)
    try:
        with slot():
            result = await run(face.verify, uid, photo)
    except (face.Rejected, UnidentifiedImageError):
        raise HTTPException(422)
    matched = bool(result["matched"])
    request.state.outcome = "matched" if matched else "not-matched"
    return {"matched": matched}
