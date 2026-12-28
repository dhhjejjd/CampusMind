"""One-shot, fixed-host DeepSeek client. Never include request headers in receipts."""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

MODEL = "deepseek-flash"
URL = "https://api.deepseek.com/v1/chat/completions"
# Conservative peak CNY per million tokens. An estimate, not an invoice.
TARIFF = {"cacheHit": 0.04, "cacheMiss": 2, "outputTokens": 8}


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def estimate(rows):
    # Accumulate in hundredths of a micro-yuan before converting once.
    return sum(row[k] * round(TARIFF[k] * 100) for row in rows for k in TARIFF) / 100_000_000


def payload(system, user, *, json_mode=False, tokens=1100):
    data = {"model": MODEL, "temperature": 0, "max_tokens": tokens, "thinking": {"type": "disabled"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if json_mode:
        data["response_format"] = {"type": "json_object"}
    return data


def client(key_file):
    import httpx
    key = (Path(key_file).read_text("utf-8-sig") if key_file else os.getenv("DEEPSEEK_API_KEY", "")).strip()
    require(key and not any(ch.isspace() for ch in key), "set DEEPSEEK_API_KEY or --key-file")
    return httpx.Client(timeout=90, trust_env=False, follow_redirects=False,
                        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})


def call(http, request):
    encoded = canon(request)
    start = time.perf_counter_ns()
    response = http.post(URL, content=encoded)
    ms = max(1, round((time.perf_counter_ns() - start) / 1e6))
    require(response.status_code == 200, f"provider HTTP {response.status_code}; stopped without retry")
    data = response.json()
    choice = data["choices"][0]
    raw, usage = choice["message"]["content"], data["usage"]
    require(data["model"] == MODEL and isinstance(raw, str), "unexpected model or response")
    require(choice["finish_reason"] == "stop", "incomplete output")
    return dict(status=200, model=data["model"], ms=ms, raw=raw, responseSha=sha(raw.encode()),
                promptSha=sha(encoded), promptTokens=usage["prompt_tokens"], outputTokens=usage["completion_tokens"],
                cacheHit=usage["prompt_cache_hit_tokens"], cacheMiss=usage["prompt_cache_miss_tokens"])


def validate_call(row, request):
    require(row["status"] == 200 and row["model"] == MODEL, "provider status/model")
    require(row["promptSha"] == sha(canon(request)), "request mismatch")
    require(row["raw"] and row["responseSha"] == sha(row["raw"].encode()), "response mismatch")
    for key in ("ms", "promptTokens", "outputTokens", "cacheHit", "cacheMiss"):
        require(type(row[key]) is int and row[key] >= (0 if key.startswith("cache") else 1), "invalid " + key)
    require(row["promptTokens"] == row["cacheHit"] + row["cacheMiss"], "token accounting")
    require(row["outputTokens"] <= request["max_tokens"], "token limit")


def persist(file, value):
    file.write(canon(value) + b"\n")
    file.flush()
    os.fsync(file.fileno())
