"""Bundled open-source Mandarin TTS using Piper's xiao_ya voice.

The model is downloaded once by the AI service and cached on its data volume.
Browser clients receive WAV audio and never need a local voice pack.
"""
from __future__ import annotations

import hashlib
import io
import logging
import os
import re
import threading
import wave
from pathlib import Path

import httpx

MODEL_ROOT = Path(os.getenv("TTS_MODEL_DIR", str(Path(os.getenv("DATA_DIR", "/data")) / "models" / "tts")))
MODEL_NAME = "zh_CN-xiao_ya-medium"
MODEL_URL = os.getenv(
    "TTS_MODEL_URL",
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/zh/zh_CN/xiao_ya/medium/zh_CN-xiao_ya-medium.onnx",
)
CONFIG_URL = os.getenv(
    "TTS_CONFIG_URL",
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/zh/zh_CN/xiao_ya/medium/zh_CN-xiao_ya-medium.onnx.json",
)
MIRROR_MODEL_URL = MODEL_URL.replace("https://huggingface.co/", "https://hf-mirror.com/")
MIRROR_CONFIG_URL = CONFIG_URL.replace("https://huggingface.co/", "https://hf-mirror.com/")
_voice = None
_lock = threading.Lock()
_LOGGER = logging.getLogger("campus.ai.tts")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _expected_sha256(kind: str) -> str | None:
    name = "TTS_MODEL_SHA256" if kind == "model" else "TTS_CONFIG_SHA256"
    value = os.getenv(name, "").strip().lower()
    if not value:
        # Remote model downloads are supply-chain inputs. Refuse them unless an
        # operator pins the digest. A deliberate local escape hatch exists for
        # disposable development only and is never enabled by default.
        require = os.getenv("TTS_REQUIRE_SHA256", "1").strip().lower() in {"1", "true", "yes", "on"}
        if require:
            raise RuntimeError(f"{name} is required before downloading the TTS {kind}")
        return None
    if not _SHA256_RE.fullmatch(value):
        raise RuntimeError(f"{name} must be a 64-character hexadecimal SHA-256 digest")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify(path: Path, expected: str | None, label: str) -> None:
    if expected is None:
        _LOGGER.warning("TTS %s has no configured SHA-256; set TTS_%s_SHA256 or enable a trusted image", label, label.upper())
        return
    actual = _sha256(path)
    if not hmac_compare(actual, expected):
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        raise RuntimeError(f"TTS {label} SHA-256 mismatch")


def hmac_compare(left: str, right: str) -> bool:
    # Avoid a timing-sensitive ordinary string comparison for digests.
    import hmac
    return hmac.compare_digest(left.encode("ascii"), right.encode("ascii"))


def _download_once(url: str, target: Path, expected: str | None, label: str) -> None:
    timeout = httpx.Timeout(180, connect=10)
    tmp = target.with_suffix(target.suffix + ".part")
    try:
        with httpx.stream("GET", url, timeout=timeout, follow_redirects=True) as response:
            response.raise_for_status()
            with tmp.open("wb") as out:
                for block in response.iter_bytes(1024 * 1024):
                    out.write(block)
        _verify(tmp, expected, label)
        tmp.replace(target)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass


def _download(url: str, target: Path, fallback: str | None = None, expected: str | None = None, label: str = "model") -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        _download_once(url, target, expected, label)
    except (httpx.HTTPError, OSError):
        if not fallback or fallback == url:
            raise
        _download_once(fallback, target, expected, label)


def _load():
    global _voice
    if _voice is not None:
        return _voice
    with _lock:
        if _voice is not None:
            return _voice
        model = MODEL_ROOT / f"{MODEL_NAME}.onnx"
        config = MODEL_ROOT / f"{MODEL_NAME}.onnx.json"
        model_sha = _expected_sha256("model")
        config_sha = _expected_sha256("config")
        if not model.exists() or model.stat().st_size < 1_000_000:
            _download(MODEL_URL, model, MIRROR_MODEL_URL, model_sha, "model")
        else:
            _verify(model, model_sha, "model")
        if not config.exists() or config.stat().st_size < 100:
            _download(CONFIG_URL, config, MIRROR_CONFIG_URL, config_sha, "config")
        else:
            _verify(config, config_sha, "config")
        from piper import PiperVoice

        _voice = PiperVoice.load(model, config_path=config)
        return _voice


def synthesize(text: str) -> bytes:
    clean = " ".join(text.split()).strip()
    if not clean or len(clean) > 420:
        raise ValueError("text must contain 1 to 420 characters")
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        _load().synthesize_wav(clean, wav)
    return output.getvalue()
