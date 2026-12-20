"""Bundled open-source Mandarin TTS using Piper's xiao_ya voice.

The model is downloaded once by the AI service and cached on its data volume.
Browser clients receive WAV audio and never need a local voice pack.
"""
from __future__ import annotations

import io
import os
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


def _download(url: str, target: Path, fallback: str | None = None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".part")
    try:
        timeout = httpx.Timeout(180, connect=10)
        with httpx.stream("GET", url, timeout=timeout, follow_redirects=True) as response:
            response.raise_for_status()
            with tmp.open("wb") as out:
                for block in response.iter_bytes(1024 * 1024):
                    out.write(block)
    except Exception:
        if not fallback or fallback == url:
            raise
        with httpx.stream("GET", fallback, timeout=timeout, follow_redirects=True) as response:
            response.raise_for_status()
            with tmp.open("wb") as out:
                for block in response.iter_bytes(1024 * 1024):
                    out.write(block)
    tmp.replace(target)


def _load():
    global _voice
    if _voice is not None:
        return _voice
    with _lock:
        if _voice is not None:
            return _voice
        model = MODEL_ROOT / f"{MODEL_NAME}.onnx"
        config = MODEL_ROOT / f"{MODEL_NAME}.onnx.json"
        if not model.exists() or model.stat().st_size < 1_000_000:
            _download(MODEL_URL, model, MIRROR_MODEL_URL)
        if not config.exists() or config.stat().st_size < 100:
            _download(CONFIG_URL, config, MIRROR_CONFIG_URL)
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
