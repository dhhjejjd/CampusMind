"""Run the browser rehearsal against a fresh, disposable loopback deployment."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

from run_spring_checks import ROOT, node, ports, ready, register_student

sys.path.insert(0, str(ROOT / "ai-service"))
from policy_snapshot import GRAPH_SHA256, policy_index


def main():
    started = time.monotonic()
    runtime = ROOT / ".runtime"
    tomcat = Path(os.getenv("CM_TOMCAT", runtime / "apache-tomcat-10.1.34"))
    h2 = Path(os.getenv("CM_H2", runtime / "h2.jar"))
    if not (tomcat / "bin/bootstrap.jar").is_file() or not h2.is_file():
        raise SystemExit("Set CM_TOMCAT and CM_H2 to a local Tomcat 10 installation and H2 jar.")
    if not (ROOT / "target/ROOT.war").is_file():
        raise SystemExit("Build the Vue UI and package the WAR before running the rehearsal.")
    portable = runtime / "library-env/Scripts/python.exe"
    interpreter = os.getenv("CAMPUS_LIBRARY_PYTHON") or (str(portable) if portable.exists() else sys.executable)
    # Do not inherit cloud credentials or a live service URL. local_run generates the pair's token.
    for key in tuple(os.environ):
        if key.startswith(("CAMPUS_", "AI_", "DEEPSEEK_", "OPENAI_", "DASHSCOPE_", "IDENTITY_")) and key != "CAMPUS_BROWSER":
            del os.environ[key]
    os.environ.pop("INTERNAL_API_TOKEN", None)
    os.environ.update(CAMPUS_LIBRARY_PYTHON=interpreter, CAMPUS_LIBRARY_HOST="127.0.0.1",
                      NO_PROXY="127.0.0.1,localhost", PYTHONDONTWRITEBYTECODE="1")

    # The graph supplies the reading material. The portable Q&A step retrieves
    # excerpts from that material without pretending to be cloud generation.
    question = "病假和缓考分别需要什么材料？"
    evidence = policy_index().search_adaptive_v2(question, limit=10)["evidence"][:2]
    if len({c["docId"] for c in evidence}) != 2:
        raise RuntimeError("expected two distinct source documents")
    port, registry, eligibility = ports(3)
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="campus-rehearsal-") as folder:
        root = Path(folder)
        args = ["--tomcat", tomcat.resolve(), "--h2", h2.resolve(), "--bind-host", "127.0.0.1",
                "--port", port, "--rmi-port", registry, "--rmi-service-port", eligibility, "--data", root / "demo"]
        with node(root, "web", args) as log:
            ready(base, log)
            uid, password = "rehearse" + secrets.token_hex(4), "T-" + secrets.token_urlsafe(24)
            register_student(base, uid, password)
            # No credentials in argv, console, screenshots or the published JSON.
            context = dict(base=base, user=uid, password=password, evidence=evidence, question=question,
                           graphSha256=GRAPH_SHA256, setupMs=round((time.monotonic() - started) * 1000))
            result = subprocess.run(["node", "lab/demo-autoplay.cjs", "--isolated", *sys.argv[1:]],
                                    cwd=ROOT, input=json.dumps(context).encode("ascii"),
                                    timeout=max(1, 180 - (time.monotonic() - started)))
            return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
