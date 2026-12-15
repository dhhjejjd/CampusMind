"""Preflight and HTTP readiness checks for the campus Compose deployment."""
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.request


def check_config(config):
    password = config["services"]["primary"]["environment"]["CAMPUS_REPL_PASSWORD"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]{16,32}", password):
        raise SystemExit("Invalid replication password length or alphabet. Restore matching credentials or coordinate rotation on primary and replica before retrying.")


def wait_ready(address, timeout=120):
    if not re.fullmatch(r"127\.0\.0\.1:[0-9]+", address):
        raise SystemExit("Expected one loopback gateway binding.")
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with client.open("http://" + address + "/api/state", timeout=4) as response:
                data = json.load(response)
                if isinstance(data, dict) and data.get("mode") and isinstance(data.get("events"), list):
                    return
        except (OSError, ValueError, http.client.HTTPException):
            pass
        time.sleep(1)
    raise SystemExit("Gateway /api/state did not become ready. Inspect project logs, then retry.")


if __name__ == "__main__":
    if sys.argv[1] == "config":
        check_config(json.load(sys.stdin))
    elif sys.argv[1] == "ready":
        wait_ready(sys.argv[2])
    else:
        raise SystemExit(2)
