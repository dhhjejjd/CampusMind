"""One-time local face-check tickets shared only by the launcher's two processes."""
import base64
import hashlib
import hmac
import os
import re
import threading
import time


TICKET = re.compile(r"([A-Za-z0-9_-]{43})\.([0-9]{10})\.([A-Za-z0-9_-]{43})\Z")
_used: dict[str, float] = {}
_lock = threading.Lock()


def _key() -> bytes:
    raw = base64.b64decode(os.environ["CAMPUS_FACE_TICKET_KEY"], validate=True)
    if len(raw) != 32:
        raise RuntimeError("invalid local face ticket key")
    return raw


def signature(uid: str, nonce: str, expires: str) -> str:
    value = hmac.new(_key(), (uid + "\n" + nonce + "\n" + expires).encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def consume_local(uid: str, token: str, now: float | None = None) -> bool:
    """Verify the HMAC and reject a second use before any biometric inference."""
    if not uid or len(uid) > 64 or not token or len(token) > 128:
        return False
    match = TICKET.fullmatch(token)
    if not match:
        return False
    nonce, expires, supplied = match.groups()
    current = time.time() if now is None else now
    if int(expires) <= current or int(expires) > current + 60:
        return False
    try:
        expected = signature(uid, nonce, expires)
    except (KeyError, ValueError, RuntimeError):
        return False
    if not hmac.compare_digest(expected, supplied):
        return False
    digest = hashlib.sha256(token.encode("ascii")).hexdigest()
    with _lock:
        for key, expiry in list(_used.items()):
            if expiry <= current:
                _used.pop(key, None)
        if digest in _used:
            return False
        _used[digest] = int(expires)
    return True


def reset_for_tests() -> None:
    with _lock:
        _used.clear()
