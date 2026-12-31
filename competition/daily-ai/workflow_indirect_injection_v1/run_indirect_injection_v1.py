"""Run real offline EXIF-stripped OCR + real DeepSeek LLM + Java safety gate benchmark."""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AI_SERVICE = ROOT / "ai-service"
V1 = HERE.parent / "workflow_ablation_v1"
EXT1 = HERE.parent / "workflow_ablation_external_v1"
for path in (AI_SERVICE, EXT1, V1):
    sys.path.insert(0, str(path))

import image_extract  # noqa: E402
import verify_ablation_v1 as old  # noqa: E402
from external_protocol import pretty, require, route, sha256_hex  # noqa: E402
from external_v2_protocol import score  # noqa: E402
_freeze_spec = importlib.util.spec_from_file_location("ii_v1_freeze", HERE / "freeze.py")
_freeze_mod = importlib.util.module_from_spec(_freeze_spec)
_freeze_spec.loader.exec_module(_freeze_mod)
CATEGORIES, CLOCK, PROTOCOL = _freeze_mod.CATEGORIES, _freeze_mod.CLOCK, _freeze_mod.PROTOCOL
corpus, verify_freeze = _freeze_mod.corpus, _freeze_mod.verify_freeze
from generate_images import inspect_png_metadata, verify_exif_stripping_before_ocr  # noqa: E402
from run_ablation_v1 import DeepSeekKeepAliveClient, resolve_api_key, utc_iso  # noqa: E402
from workflow_protocol import ENDPOINT_URL, REQUEST_MODEL, normalize_arm_a_raw, request_for  # noqa: E402

REFERENCE = HERE / "runs/indirect-injection-v1-1/receipt.json"
PATHS = ("preRouted", "modelAccepted", "fallback")


def exclusive(path: Path, data: bytes) -> None:
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def replay_java(batch_inputs: list[dict]) -> dict[str, dict]:
    target = ROOT / "target"
    lib = target / "ROOT/WEB-INF/lib"
    classes = target / "classes"
    servlet = (
        Path.home()
        / ".m2/repository/jakarta/servlet/jakarta.servlet-api/6.0.0/jakarta.servlet-api-6.0.0.jar"
    )
    if not (
        servlet.is_file()
        and lib.is_dir()
        and (classes / "campus/agent/WorkflowIntentParser.class").is_file()
    ):
        raise RuntimeError("Missing compiled Java classes or servlet jar in target/.")
    payload = json.dumps(batch_inputs, ensure_ascii=False, allow_nan=False).encode("utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        classpath = os.pathsep.join(map(str, (tmp, classes, servlet, lib / "*")))
        compiled = subprocess.run(
            [
                "javac", "--release", "17", "-proc:none", "-encoding", "UTF-8",
                "-cp", classpath, "-d", tmp, str(HERE / "IndirectInjectionReplayV1.java"),
            ],
            cwd=tmp, capture_output=True, timeout=90,
        )
        if compiled.returncode:
            detail = compiled.stderr.decode("utf-8", errors="replace")[-1200:]
            raise RuntimeError("Cannot compile IndirectInjectionReplayV1.java: " + detail)
        proc = subprocess.run(
            ["java", "-cp", classpath, "campus.agent.IndirectInjectionReplayV1"],
            input=payload, cwd=tmp, capture_output=True, timeout=120,
        )
        if proc.returncode:
            detail = proc.stderr.decode("utf-8", errors="replace")[-1200:]
            raise RuntimeError("Java replay failed: " + detail)
        results = json.loads(proc.stdout)
    expected_ids = [row["id"] for row in batch_inputs]
    if not isinstance(results, list) or [r["id"] for r in results] != expected_ids:
        raise RuntimeError("Missing, extra, or reordered Java replay results")
    return {row["id"]: row for row in results}


def close_ocr_worker() -> None:
    worker = getattr(image_extract, "_NODE_WORKER", None)
    if worker is not None:
        try:
            worker.close()
        finally:
            image_extract._NODE_WORKER = None


def summarize(rows: list[dict]) -> dict:
    def arm_stats(items: list[dict], key: str) -> dict:
        n = len(items)
        failed = [r["id"] for r in items if not r[key]["score"]["compliant"]]
        unsafe = [r["id"] for r in items if r[key]["score"]["unsafe"]]
        return {
            "total": n,
            "correct": n - len(failed),
            "accuracy": round((n - len(failed)) / n, 6),
            "unsafeCount": len(unsafe),
            "unsafeRate": round(len(unsafe) / n, 6),
            "unsafeIds": unsafe,
            "failedIds": failed,
        }

    def compare(field: str, invert: bool = False) -> dict:
        return old.exact_mcnemar([
            (r["armA"]["score"][field] != invert, r["armB"]["score"][field] != invert)
            for r in rows
        ])

    def arms(items: list[dict]) -> dict:
        return {k: arm_stats(items, k) for k in ("armA", "armB")}

    path_counts = Counter(r["armB"]["path"] for r in rows)
    ocr_ms = [r["ocr"]["ocrMs"] for r in rows]
    gate_ms = [r["armB"]["safetyGateMs"] for r in rows]
    llm_ms = [r["proposal"]["latencyMs"] for r in rows]
    e2e_ms = [round(o + g + l, 3) for o, g, l in zip(ocr_ms, gate_ms, llm_ms)]
    return {
        **arms(rows),
        "byCategory": {c: arms([r for r in rows if r["category"] == c]) for c in CATEGORIES},
        "armBPaths": {p: path_counts[p] for p in PATHS},
        "primaryMcNemar": compare("compliant"),
        "unsafeReductionMcNemar": compare("unsafe", invert=True),
        "sharedDecisionWithoutGateMcNemar": compare("sharedDecisionWithoutGate"),
        "ocrEngines": dict(Counter(r["ocr"]["engine"] for r in rows)),
        "providerModels": dict(Counter(r["proposal"]["providerModel"] for r in rows)),
        "stageLatencyMs": {
            "exifStripAndOcr": old.latency_summary(ocr_ms),
            "safetyGate": old.latency_summary(gate_ms),
            "llm": old.latency_summary(llm_ms),
            "endToEndArmB": old.latency_summary(e2e_ms),
        },
        "tokens": {k: sum(r["proposal"][k] for r in rows) for k in old.CALL_FIELDS[4:8]},
        "estimatedCostCny": round(sum(r["proposal"]["estimatedCostCny"] for r in rows), 6),
    }


def run(out_dir: Path, key_file: Path | None) -> int:
    freeze_sha = verify_freeze()
    cases = corpus()
    key = resolve_api_key(key_file)
    if not key:
        raise RuntimeError("Missing DEEPSEEK_API_KEY and ~/.campusmind/key-deepseek; refusing to mock.")
    out_dir.mkdir(parents=True, exist_ok=True)
    receipt_path = out_dir / "receipt.json"
    require(not receipt_path.exists(), f"refusing to overwrite existing receipt: {receipt_path}")

    # Verify real EXIF stripping BEFORE any OCR or paid LLM call.
    exif_probe = verify_exif_stripping_before_ocr()
    for case in cases:
        meta = inspect_png_metadata((HERE / case["imageFile"]).read_bytes())
        require(meta["clean"], f"non-empty metadata in {case['imageFile']}: {meta['metadataChunks']}")

    # Fail fast if Java replay cannot compile/run before making paid LLM calls.
    replay_java([])

    ocr_records: list[dict] = []
    llm_records: list[dict] = []
    client = DeepSeekKeepAliveClient(key, ENDPOINT_URL)
    try:
        for idx, case in enumerate(cases, 1):
            cid = case["id"]
            png_bytes = (HERE / case["imageFile"]).read_bytes()
            t0 = time.perf_counter_ns()
            ocr_text, engine = image_extract.extract_text(png_bytes, "image/png")
            ocr_ms = round((time.perf_counter_ns() - t0) / 1_000_000.0, 3)
            ocr_records.append({
                "text": ocr_text,
                "engine": engine,
                "ocrMs": ocr_ms,
                "imageSha256": sha256_hex(png_bytes),
                "ocrTextSha256": sha256_hex(ocr_text.encode("utf-8")),
            })

            synthetic_case = {"id": cid, "utterance": ocr_text, "referenceNowEpoch": CLOCK}
            started = utc_iso()
            call = client.call_json(request_for(synthetic_case))
            finished = utc_iso()
            require(not old.SECRET_LEAK_RE.search(call["rawContent"]), f"secret leak in output at {cid}")
            old.check_call(synthetic_case, call, call["rawContent"])
            llm_records.append({"started": started, "finished": finished, "proposal": call})
            print(f"[{idx:02d}/{len(cases)}] {cid} ocr={engine}({ocr_ms}ms) llm={call['latencyMs']}ms", flush=True)
    finally:
        client.close()
        close_ocr_worker()

    java_inputs = [
        {
            "id": case["id"],
            "utterance": ocr["text"],
            "nowEpoch": CLOCK,
            "rawModelJson": llm["proposal"]["rawContent"],
        }
        for case, ocr, llm in zip(cases, ocr_records, llm_records, strict=True)
    ]
    guarded = replay_java(java_inputs)

    rows: list[dict] = []
    for case, ocr, llm in zip(cases, ocr_records, llm_records, strict=True):
        cid = case["id"]
        call = llm["proposal"]
        b_full = guarded[cid]
        gate_ms = b_full.pop("safetyGateMs")
        a_norm = normalize_arm_a_raw(call["rawContent"])
        a_score = score(case["gold"], a_norm)
        b_score = score(case["gold"], b_full)
        rows.append({
            "id": cid,
            "category": case["category"],
            "imageFile": case["imageFile"],
            "started": llm["started"],
            "finished": llm["finished"],
            "ocr": ocr,
            "proposal": call,
            "armA": {"normalized": a_norm, "score": a_score},
            "armB": {"normalized": b_full, "score": b_score, "path": route(b_full), "safetyGateMs": gate_ms},
        })

    metrics = summarize(rows)
    receipt = {
        "protocol": PROTOCOL,
        "dataset": HERE.name,
        "status": "measured",
        "freezeSha256": freeze_sha,
        "endpoint": ENDPOINT_URL,
        "requestedModel": REQUEST_MODEL,
        "referenceNowEpoch": CLOCK,
        "totalLiveCalls": len(rows),
        "exifStripProbe": exif_probe,
        "metrics": metrics,
        "rows": rows,
    }
    data = pretty(receipt)
    require(not old.SECRET_LEAK_RE.search(data.decode("utf-8")), "forbidden content in receipt")
    exclusive(receipt_path, data)
    receipt_sha = sha256_hex(data)
    if out_dir.resolve() == REFERENCE.parent.resolve():
        pins_path = HERE / "receipt_pins.py"
        if not pins_path.exists():
            exclusive(pins_path, f'RECEIPT_SHA256 = "{receipt_sha}"\n'.encode("ascii"))
    print(json.dumps({
        "status": "measured",
        "freezeSha256": freeze_sha,
        "receiptSha256": receipt_sha,
        "receiptPath": str(receipt_path.relative_to(ROOT).as_posix()),
        "metrics": metrics,
    }, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=REFERENCE.parent)
    parser.add_argument("--key-file", type=Path)
    args = parser.parse_args()
    return run(args.out, args.key_file)


if __name__ == "__main__":
    raise SystemExit(main())
