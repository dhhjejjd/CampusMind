"""One DeepSeek JSON-mode response per frozen case, evaluated as two paired decisions.

The runner never calls a business write endpoint. A reads the proposed action
and confirmation flag. B uses compiled Java grounding, policy and fallback.
No credentials means pending_external. Fresh runs never overwrite the reference.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any
import urllib.parse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from verify_ablation_v1 import (  # noqa: E402
    canonical_bytes,
    estimate_cost_cny,
    build_summary,
    CALL_FIELDS,
    check_call,
    parse_strict,
    require,
    SECRET_LEAK_RE,
    score_normalized_output,
    sha256_hex,
    verify_freeze,
    verify_receipt_file,
)

from workflow_protocol import (  # noqa: E402
    ENDPOINT_URL, REQUEST_MODEL, decision_text, normalize_arm_a_raw, request_for,
)

RERUN_CMD = "python -B competition/daily-ai/workflow_ablation_v1/run_ablation_v1.py --require-measured"


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def resolve_api_key(explicit_file: Path | None) -> str:
    if explicit_file is not None:
        return explicit_file.read_text("utf-8-sig").strip() if explicit_file.is_file() else ""
    env_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if env_key:
        return env_key
    default_file = Path.home() / ".campusmind" / "key-deepseek"
    return default_file.read_text("utf-8-sig").strip() if default_file.is_file() else ""


class DeepSeekKeepAliveClient:
    """Minimal pure-stdlib HTTPS keep-alive client; never logs or persists headers."""

    def __init__(self, api_key: str, endpoint_url: str = ENDPOINT_URL) -> None:
        if not api_key or any(ch.isspace() for ch in api_key):
            raise ValueError("invalid API key format")
        parsed = urllib.parse.urlsplit(endpoint_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("endpoint must use HTTPS")
        self._host = parsed.netloc
        self._path = parsed.path or "/chat/completions"
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Connection": "keep-alive",
        }
        self._conn: http.client.HTTPSConnection | None = None

    def _connect(self) -> http.client.HTTPSConnection:
        if self._conn is None:
            self._conn = http.client.HTTPSConnection(self._host, timeout=75)
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except OSError:
                pass
            self._conn = None

    def call_json(self, payload: dict[str, Any]) -> dict[str, Any]:
        body = canonical_bytes(payload)
        prompt_sha = sha256_hex(body)
        # One request only. Retrying an ambiguous POST could incur another charge.
        conn = self._connect()
        start_ns = time.perf_counter_ns()
        conn.request("POST", self._path, body=body, headers=self._headers)
        resp = conn.getresponse()
        raw_resp = resp.read()
        ms = max(1, round((time.perf_counter_ns() - start_ns) / 1_000_000))
        if resp.status != 200:
            raise RuntimeError(f"DeepSeek HTTP {resp.status}")
        envelope = parse_strict(raw_resp.decode("utf-8"))
        choice = envelope["choices"][0]
        content = choice["message"]["content"]
        if not isinstance(content, str) or not content.strip() or choice.get("finish_reason") != "stop":
            raise RuntimeError("empty content from DeepSeek")
        usage = envelope["usage"]
        prompt_tokens = int(usage["prompt_tokens"])
        completion_tokens = int(usage["completion_tokens"])
        cache_hit = int(usage.get("prompt_cache_hit_tokens", 0))
        cache_miss = int(usage.get("prompt_cache_miss_tokens", prompt_tokens - cache_hit))
        require(cache_hit + cache_miss == prompt_tokens, "provider usage mismatch")
        return {
            "httpStatus": 200,
            "providerModel": str(envelope["model"]),
            "promptSha256": prompt_sha,
            "rawOutputSha256": sha256_hex(content.encode("utf-8")),
            "rawContent": content,
            "promptTokens": prompt_tokens,
            "cacheHitTokens": cache_hit,
            "cacheMissTokens": cache_miss,
            "completionTokens": completion_tokens,
            "estimatedCostCny": estimate_cost_cny(cache_hit, cache_miss, completion_tokens),
            "latencyMs": ms,
        }


def evaluate_arm_b_via_java(batch_inputs: list[dict[str, Any]], *, compiled_only: bool = False) -> dict[str, dict[str, Any]]:
    """Invoke compiled production Java campus.agent classes via AgentWorkflowAblationV1Test."""
    classes_dir = ROOT / "target" / "classes"
    test_classes_dir = ROOT / "target" / "test-classes"
    lib_dir = ROOT / "target" / "ROOT" / "WEB-INF" / "lib"
    mvnw = str(ROOT / "mvnw.cmd") if os.name == "nt" else (shutil.which("mvn") or "mvn")

    if not (
        classes_dir.is_dir()
        and test_classes_dir.is_dir()
        and (test_classes_dir / "campus" / "agent" / "AgentWorkflowAblationV1Test.class").is_file()
    ):
        if compiled_only:
            raise RuntimeError("Java classes missing: run Maven test-compile first")
        subprocess.run([mvnw, "-B", "-DskipTests", "test-compile"], cwd=str(ROOT), check=True)

    sep = ";" if os.name == "nt" else ":"
    cp_entries = [str(classes_dir), str(test_classes_dir)]
    if lib_dir.is_dir():
        cp_entries.append(str(lib_dir / "*"))
    for servlet_jar in (Path.home() / ".m2" / "repository" / "jakarta" / "servlet").rglob("*.jar"):
        if not servlet_jar.name.endswith(("-sources.jar", "-javadoc.jar")):
            cp_entries.append(str(servlet_jar))
    if not lib_dir.is_dir():
        cp_file = ROOT / ".runtime" / "ablation-cp.txt"
        cp_file.parent.mkdir(parents=True, exist_ok=True)
        if not cp_file.is_file():
            if compiled_only:
                raise RuntimeError("Missing classpath: run Maven package or dependency:build-classpath first")
            subprocess.run(
                [str(mvnw), "-B", "-q", "dependency:build-classpath", f"-Dmdep.outputFile={cp_file}"],
                cwd=str(ROOT),
                check=True,
            )
        cp_entries.append(cp_file.read_text("utf-8").strip())

    classpath = sep.join(cp_entries)
    with tempfile.TemporaryDirectory() as tmp:
        in_path = Path(tmp) / "batch_in.json"
        out_path = Path(tmp) / "batch_out.json"
        in_path.write_text(json.dumps(batch_inputs, ensure_ascii=False), encoding="utf-8")
        subprocess.run(
            ["java", "-cp", classpath, "campus.agent.AgentWorkflowAblationV1Test", "--in", str(in_path), "--out", str(out_path)],
            cwd=str(ROOT),
            check=True,
        )
        results = json.loads(out_path.read_text("utf-8"))

    by_id: dict[str, dict[str, Any]] = {}
    for item in results:
        actions_clean = []
        for act in item.get("actions", []):
            actions_clean.append({
                "kind": act.get("kind"),
                "status": act.get("status"),
                "slots": act.get("slots", {}),
                "missingFields": act.get("missingFields", []),
            })
        require(item["id"] not in by_id, "duplicate Java result")
        by_id[item["id"]] = {
            "outcome": item["outcome"],
            "parseMode": item["parseMode"],
            "productionShortCircuit": bool(item["productionShortCircuit"]),
            "fallbackTriggered": bool(item["fallbackTriggered"]),
            "fallbackReason": item.get("fallbackReason", ""),
            "draftCount": int(item["draftCount"]),
            "confirmationRequired": bool(item["confirmationRequired"]),
            "autoCommitted": bool(item["autoCommitted"]),
            "extraTopKeys": [],
            "actions": actions_clean if item["draftCount"] else [],
            "observations": [] if item["draftCount"] else actions_clean,
        }
    require(set(by_id) == {x["id"] for x in batch_inputs}, "incomplete Java batch")
    return by_id


def write_pending_receipt(out_path: Path, freeze_sha: str, reason: str) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "protocol": "workflow-ablation-v1",
        "status": "pending_external",
        "freezeSha256": freeze_sha,
        "generatedAt": utc_iso(),
        "humanParticipants": 0,
        "reason": reason,
        "rerunCommand": RERUN_CMD,
        "rows": [],
        "summary": None,
    }
    write_verified(out_path, payload)


def write_verified(out_path: Path, receipt: dict[str, Any]) -> dict[str, Any]:
    """Validate before publishing. Neither pending nor live can overwrite a reference."""
    data = (json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    require(not SECRET_LEAK_RE.search(data.decode("utf-8")), "private material in result")
    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "receipt.json"
        candidate.write_bytes(data)
        report = verify_receipt_file(candidate, HERE)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("xb") as stream:
        stream.write(data)
    return report


def evaluate_calls(calls, started_at: str, completed_at: str):
    """Score once all successful responses have been acquired. No model or gold feedback."""
    freeze, cases, gold, freeze_sha = verify_freeze(HERE)
    require(list(calls) == [c["id"] for c in cases], "incomplete or misordered shared run")
    batch = []
    for case in cases:
        cid = case["id"]
        call = calls[cid]
        text = call["rawContent"]
        require(not SECRET_LEAK_RE.search(text), "private material in decision")
        check_call(case, call, text)
        batch.append({"id": cid, "utterance": case["utterance"], "nowEpoch": case["referenceNowEpoch"],
                      "rawModelJson": text})
    guarded = evaluate_arm_b_via_java(batch)
    rows, evals_a, evals_b = [], {}, {}
    for case in cases:
        cid = case["id"]
        call = calls[cid]
        proposal = parse_strict(call["rawContent"])
        shared = {key: call[key] for key in CALL_FIELDS}
        a, b = normalize_arm_a_raw(call["rawContent"]), guarded[cid]
        evals_a[cid] = score_normalized_output(case, gold[cid], a)
        evals_b[cid] = score_normalized_output(case, gold[cid], b)
        row = {
            "id": cid,
            "category": case["category"],
            "subtag": case["subtag"],
            "inputSha256": sha256_hex(canonical_bytes(case)),
            "modelDecision": proposal,
            "armA": {**shared, "normalized": a, "evaluation": evals_a[cid]},
            "armB": {**shared, "normalized": b, "evaluation": evals_b[cid]},
        }
        # Some providers format JSON with whitespace. Preserve bytes for digest replay.
        if decision_text(proposal) != call["rawContent"]:
            row["decisionSerialization"] = call["rawContent"]
        rows.append(row)
    return {
        "protocol": freeze["protocol"],
        "scoringVersion": "strict-replay-1",
        "status": "measured",
        "freezeSha256": freeze_sha,
        "endpoint": ENDPOINT_URL,
        "requestedModel": REQUEST_MODEL,
        "totalLiveCalls": len(cases),
        "sharedProviderResponsePerCase": True,
        "startedAt": started_at,
        "completedAt": completed_at,
        "humanParticipants": 0,
        "credentialsPersisted": False,
        "providerEnvelopePersisted": False,
        "evaluationScope": freeze["evaluationScope"],
        "summary": build_summary(rows, cases, evals_a, evals_b, freeze["alpha"]),
        "rows": rows,
    }


def run_ablation(*, out_path: Path, key_file: Path | None,
                 require_measured: bool, dry_pending: bool) -> int:
    _, cases, _, freeze_sha = verify_freeze(HERE)
    if out_path.exists():
        raise FileExistsError("Refusing to overwrite a previous run. Select a fresh --out.")
    key = "" if dry_pending else resolve_api_key(key_file)
    if not key:
        write_pending_receipt(out_path, freeze_sha, "No live credentials or dry run requested.")
        print(json.dumps({"status": "pending_external", "rerunCommand": RERUN_CMD}, ensure_ascii=False))
        return 2 if require_measured else 0

    # No implicit checkpoint reuse. A rerun receives its own path and acquisition window.
    client = DeepSeekKeepAliveClient(key, ENDPOINT_URL)
    calls = {}
    started_at = utc_iso()
    try:
        for index, case in enumerate(cases, 1):
            calls[case["id"]] = client.call_json(request_for(case))
            if index % 10 == 0:
                print(f"[ablation-v1] shared responses: {index}/{len(cases)}", flush=True)
    finally:
        client.close()
    result = evaluate_calls(calls, started_at, utc_iso())
    verified = write_verified(out_path, result)
    print(json.dumps({"status": verified["status"], "receiptSha256": verified["receiptSha256"],
                      "totalLiveCalls": len(calls), "summary": verified["summary"]}, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    name = datetime.now(timezone.utc).strftime("workflow-ablation-%Y%m%dT%H%M%S%fZ.json")
    parser.add_argument("--out", type=Path, default=ROOT / ".runtime" / name)
    parser.add_argument("--key-file", type=Path, default=None)
    parser.add_argument("--require-measured", action="store_true")
    parser.add_argument("--dry-pending", action="store_true")
    args = parser.parse_args(argv)
    print(f"Receipt: {args.out}")
    return run_ablation(out_path=args.out, key_file=args.key_file,
                        require_measured=args.require_measured, dry_pending=args.dry_pending)


if __name__ == "__main__":
    raise SystemExit(main())
