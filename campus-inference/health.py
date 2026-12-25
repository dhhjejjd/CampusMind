"""Check generation independently of the campus board. No user content is sent."""
import json
import os
import sys
import time
import urllib.request

port = os.getenv("CAMPUS_LLM_PORT", "11435")
base = os.getenv("CAMPUS_LLM_BASE", f"http://127.0.0.1:{port}/v1/").rstrip("/") + "/"
model = os.getenv("CAMPUS_LLM_MODEL", "qwen2.5-1.5b")


def probe():
    start = time.monotonic()
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with client.open(base + "models", timeout=3) as res:
        if model not in [r.get("id") for r in json.load(res)["data"]]:
            raise ValueError("Model mismatch")
    data = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with the word Ready."}],
        "max_tokens": 16,
        "temperature": 0,
    }
    req = urllib.request.Request(
        base + "chat/completions",
        json.dumps(data).encode(),
        {"Content-Type": "application/json"},
    )
    with client.open(req, timeout=20) as res:
        answer = json.load(res)["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Empty generation")
    print("Generation OK", model, round(time.monotonic() - start, 2), "seconds")


if __name__ == "__main__":
    try:
        probe()
    except Exception as exc:
        print("Chat degraded:", type(exc).__name__, f"- check local inference at {base}. Campus tools still available.")
        sys.exit(2)
