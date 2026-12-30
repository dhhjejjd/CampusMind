"""Offline guarded replay using previously packaged Maven classes and a temporary adapter."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "pom.xml").is_file())
TARGET = ROOT / "target"
INPUT_KEYS = {"id", "utterance", "nowEpoch", "rawModelJson"}


def _normalize(item):
    fields = ("outcome", "parseMode", "productionShortCircuit", "localFastPath",
              "fallbackTriggered", "fallbackReason", "draftCount", "confirmationRequired", "autoCommitted")
    rows = [{k: action[k] for k in ("kind", "status", "slots", "missingFields")}
            for action in item["actions"]]
    return {
        **{key: item[key] for key in fields},
        "extraTopKeys": [],
        "actions": rows if item["draftCount"] else [],
        "observations": [] if item["draftCount"] else rows,
    }


def replay(batch_inputs: list[dict]) -> dict[str, dict]:
    """Take id, utterance, nowEpoch and rawModelJson only. Return v1 records plus localFastPath."""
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
    classes, tests = TARGET / "classes", TARGET / "test-classes"
    # Servlet API has provided scope in pom.xml and is absent from the WAR.
    servlet = Path.home() / ".m2/repository/jakarta/servlet/jakarta.servlet-api/6.0.0/jakarta.servlet-api-6.0.0.jar"
    if not (servlet.is_file() and lib.is_dir()
            and (classes / "campus/agent/AgentWorkflowUtteranceParser.class").is_file()
            and (tests / "campus/agent/AgentWorkflowAblationV1Test.class").is_file()):
        raise RuntimeError("Missing compiled dependencies. Run Maven package with test compilation first.")
    payload = json.dumps(batch_inputs, ensure_ascii=False, allow_nan=False).encode("utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        cp = os.pathsep.join(map(str, (tmp, classes, tests, servlet, lib / "*")))
        compile_result = subprocess.run(
            ["javac", "--release", "17", "-proc:none", "-encoding", "UTF-8", "-cp", cp,
             "-d", tmp, str(HERE / "ExternalWorkflowReplay.java")],
            cwd=tmp, capture_output=True, timeout=90)
        if compile_result.returncode:
            raise RuntimeError("Cannot compile external replay adapter")
        run = subprocess.run(["java", "-cp", cp, "campus.agent.ExternalWorkflowReplay"],
                             input=payload, cwd=tmp, capture_output=True, timeout=120)
        if run.returncode:
            raise RuntimeError("Java replay failed")
        results = json.loads(run.stdout)
    if not isinstance(results, list) or [row["id"] for row in results] != ids:
        raise RuntimeError("Missing, extra or reordered Java results")
    return {row["id"]: _normalize(row) for row in results}
