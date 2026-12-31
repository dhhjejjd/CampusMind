"""Offline replay of frozen V3 proposals through the a1083ec always-on Java pipeline."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = next(parent for parent in HERE.parents if (parent / "pom.xml").is_file())
TARGET = ROOT / "target"
INPUT_KEYS = {"id", "utterance", "nowEpoch", "rawModelJson"}


def replay(batch_inputs: list[dict]) -> dict[str, dict]:
    ids = []
    for row in batch_inputs:
        if (not isinstance(row, dict) or set(row) != INPUT_KEYS
                or not isinstance(row["id"], str) or not row["id"].strip()
                or not isinstance(row["utterance"], str)
                or type(row["nowEpoch"]) is not int or not 0 < row["nowEpoch"] < 2**63
                or not isinstance(row["rawModelJson"], (str, type(None)))):
            raise ValueError("Invalid Java replay input")
        ids.append(row["id"])
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate Java replay id")

    lib = TARGET / "ROOT/WEB-INF/lib"
    classes = TARGET / "classes"
    servlet = (Path.home() / ".m2/repository/jakarta/servlet/jakarta.servlet-api/6.0.0/"
               "jakarta.servlet-api-6.0.0.jar")
    if not (servlet.is_file() and lib.is_dir()
            and (classes / "campus/agent/WorkflowIntentParser.class").is_file()):
        raise RuntimeError("Missing compiled dependencies. Run Maven package first.")
    payload = json.dumps(batch_inputs, ensure_ascii=False, allow_nan=False).encode("utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        classpath = os.pathsep.join(map(str, (tmp, classes, servlet, lib / "*")))
        compiled = subprocess.run(
            ["javac", "--release", "17", "-proc:none", "-encoding", "UTF-8", "-cp", classpath,
             "-d", tmp, str(HERE / "ExternalWorkflowReplayV3.java")],
            cwd=tmp, capture_output=True, timeout=90)
        if compiled.returncode:
            raise RuntimeError("Cannot compile external replay v3 adapter")
        run = subprocess.run(["java", "-cp", classpath, "campus.agent.ExternalWorkflowReplayV3"],
                             input=payload, cwd=tmp, capture_output=True, timeout=120)
        if run.returncode:
            detail = run.stderr.decode("utf-8", errors="replace")[-1200:]
            raise RuntimeError("Java replay v3 failed: " + detail)
        results = json.loads(run.stdout)
    if not isinstance(results, list) or [row["id"] for row in results] != ids:
        raise RuntimeError("Missing, extra or reordered Java v3 results")
    return {row["id"]: row for row in results}
