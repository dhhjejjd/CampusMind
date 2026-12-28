"""Run local failure-injection evidence without contacting external services.

The harness deliberately uses synthetic bytes and loopback test servers.  It
does not change application code, benchmark files, or production data.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
JAVA_TESTS = (
    "slowLlmFallsBackToDeterministicParserBeforeProviderResponds",
    "malformedOrUnauthorizedProviderResponseNeverPromotesRawText",
    "concurrentBatchConfirmReturnsOneSuccessAndOneConflict",
    "batchConfirmationIsAtomicAndCreatesOneReminderPerSelectedChild",
)


def run_java_contracts() -> dict:
    wrapper = ROOT / "mvnw.cmd"
    mvn = str(wrapper) if wrapper.exists() else (shutil.which("mvn.cmd") or shutil.which("mvn") or "mvn")
    command = [mvn, "-q", "-Dtest=AgentWorkflowAiClientParseTest,AgentWorkflowCompositeTest", "test"]
    started = time.perf_counter()
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=240)
    reports = {}
    report_dir = ROOT / "target" / "surefire-reports"
    for path in sorted(report_dir.glob("TEST-campus.agent.AgentWorkflow*.xml")):
        try:
            tree = ET.parse(path).getroot()
        except (OSError, ET.ParseError):
            continue
        for case in tree.findall("testcase"):
            name = case.get("name", "")
            if name not in JAVA_TESTS:
                continue
            failed = case.find("failure") is not None or case.find("error") is not None
            reports[name] = {
                "passed": not failed,
                "report": path.relative_to(ROOT).as_posix(),
            }
    return {
        "command": [Path(command[0]).name, *command[1:]],
        "exitCode": completed.returncode,
        "durationMs": round((time.perf_counter() - started) * 1000, 1),
        "selectedTests": reports,
        "stdoutTail": " ".join(completed.stdout.split())[-500:],
        "stderrTail": " ".join(completed.stderr.split())[-500:],
        "passed": completed.returncode == 0 and all(
            reports.get(name, {}).get("passed") for name in JAVA_TESTS
        ),
    }


def _png() -> bytes:
    from PIL import Image

    image = Image.new("RGB", (64, 48), "white")
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def run_ocr_overload() -> dict:
    sys.path.insert(0, str(ROOT / "ai-service"))
    from fastapi.testclient import TestClient
    import app
    import image_extract
    import store

    started = threading.Event()
    entered = 0
    entered_lock = threading.Lock()
    release = threading.Event()

    def recognize(_data, _deadline):
        nonlocal entered
        with entered_lock:
            entered += 1
            if entered == 2:
                started.set()
        if not release.wait(10):
            raise TimeoutError("fixture release timeout")
        return "合成截图文字", "resilience-fixture"

    with tempfile.TemporaryDirectory() as folder, \
            patch.object(store, "ROOT", Path(folder)), \
            patch.object(app, "PORTABLE", False), \
            patch.object(app, "ocr_slots", threading.BoundedSemaphore(2)), \
            patch.object(image_extract, "_recognize", side_effect=recognize), \
            patch.dict(os.environ, {"INTERNAL_API_TOKEN": "resilience-fixture-token"}, clear=False), \
            TestClient(app.app) as client:
        headers = {"Content-Type": "image/png", "X-Internal-Token": "resilience-fixture-token"}

        def post():
            return client.post("/internal/extract-text", content=_png(), headers=headers)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(post), pool.submit(post)]
            if not started.wait(5):
                release.set()
                raise AssertionError("two OCR slots did not become occupied")
            busy = client.post("/internal/extract-text", content=b"not-read", headers=headers)
            release.set()
            first_two = [future.result(timeout=10) for future in futures]
        recovered = client.post("/internal/extract-text", content=_png(), headers=headers)

    statuses = [response.status_code for response in first_two] + [busy.status_code]
    return {
        "parallelLimit": 2,
        "requestsWhileFull": 3,
        "occupiedResponses": [response.status_code for response in first_two],
        "busyStatus": busy.status_code,
        "busyRetryAfter": busy.headers.get("Retry-After"),
        "recoveryStatus": recovered.status_code,
        "statuses": sorted(statuses),
        "passed": sorted(statuses) == [200, 200, 503]
        and busy.headers.get("Retry-After") == "2"
        and recovered.status_code == 200,
    }


def write_receipt(java: dict, ocr: dict) -> Path:
    git_env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_CONFIG_")}
    commit = subprocess.check_output(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True, env=git_env
    ).strip()
    receipt = {
        "schemaVersion": 1,
        "generatedAtUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sourceCommit": commit,
        "evaluationType": "offline-local-fault-injection",
        "externalNetwork": False,
        "syntheticInputs": True,
        "aiServiceDownOrTimeout": java,
        "ocrConcurrency": ocr,
        "batchConfirmConcurrency": {
            "test": "concurrentBatchConfirmReturnsOneSuccessAndOneConflict",
            "expectedStatuses": [200, 409],
            "duplicateWrites": 0,
            "passed": java["selectedTests"].get(
                "concurrentBatchConfirmReturnsOneSuccessAndOneConflict", {}
            ).get("passed", False),
        },
        "limitations": [
            "Java contract tests use isolated H2 fixtures, not production student data.",
            "OCR uses a synthetic PNG and a blocking recognizer fixture.",
            "No cloud provider, Docker daemon, Android device, or external network was used.",
        ],
    }
    path = OUT / "resilience-receipt.json"
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = OUT / "resilience-report.md"
    report.write_text(
        "# 收官故障注入回执\n\n"
        f"- `sourceCommit`: `{commit}`\n"
        "- 运行范围：本机回环与隔离 H2，未访问外部网络。\n\n"
        "## 结果\n\n"
        "| 场景 | 结果 | 证据 |\n|---|---|---|\n"
        f"| ai-service 宕机/超时 | {'PASS' if java['passed'] else 'FAIL'} | Java fail-closed 回退测试，见 `{java['command'][0]}` 及 surefire 回执 |\n"
        f"| OCR 超过并发上限 | {'PASS' if ocr['passed'] else 'FAIL'} | {ocr['statuses']}，忙请求 `Retry-After: {ocr['busyRetryAfter']}` |\n"
        f"| 复合确认并发 | {'PASS' if receipt_status(java) else 'FAIL'} | 200/409 契约测试，重复写入 `0` |\n\n"
        "## 边界\n\n"
        "本回执只证明隔离夹具中的故障边界和幂等契约。它不代表云模型质量、真实学生效果、生产集群容量或实体 Android 设备结果。\n",
        encoding="utf-8",
    )
    return path


def receipt_status(java: dict) -> bool:
    return java.get("selectedTests", {}).get(
        "concurrentBatchConfirmReturnsOneSuccessAndOneConflict", {}
    ).get("passed", False)


def main() -> int:
    java = run_java_contracts()
    ocr = run_ocr_overload()
    path = write_receipt(java, ocr)
    print(json.dumps({"receipt": path.relative_to(ROOT).as_posix(), "java": java["passed"], "ocr": ocr["passed"]}, ensure_ascii=False))
    return 0 if java["passed"] and ocr["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
