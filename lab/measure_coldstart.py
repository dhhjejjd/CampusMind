"""Measure a truly fresh portable launch until the public health endpoint answers."""
import argparse
import datetime
import hashlib
import json
import os
import pathlib
import platform
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", 0))
        return candidate.getsockname()[1]


def digest(path):
    value = hashlib.sha256()
    with pathlib.Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def stop_tree(process):
    if process.poll() is not None:
        return
    process.send_signal(signal.CTRL_BREAK_EVENT)
    try:
        process.wait(timeout=20)
        return
    except subprocess.TimeoutExpired:
        pass
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        process.terminate()
    process.wait(timeout=20)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("--baseline", type=pathlib.Path, default=ROOT / "work/qualitydebt395/baseline-coldstart.json")
    args = parser.parse_args()
    runtime = ROOT / ".runtime"
    tomcat = runtime / "apache-tomcat-10.1.34"
    h2 = runtime / "h2.jar"
    war = ROOT / "target/ROOT.war"
    for required in (tomcat, h2, war):
        if not required.exists():
            raise SystemExit("missing required cold-start input: " + required.name)
    port, rmi_port, service_port = free_port(), free_port(), free_port()
    data = pathlib.Path(tempfile.mkdtemp(prefix="cold-receipt-", dir=runtime))
    log = data / "startup.log"
    started = time.perf_counter()
    try:
        command = [
            sys.executable, "-B", str(ROOT / "local_run.py"),
            "--tomcat", str(tomcat), "--h2", str(h2), "--java", "java",
            "--port", str(port), "--rmi-port", str(rmi_port),
            "--rmi-service-port", str(service_port), "--data", str(data),
        ]
        creation = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        with log.open("wb") as output:
            process = subprocess.Popen(
                command, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT,
                creationflags=creation,
            )
            deadline = time.monotonic() + 90
            ready = False
            try:
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        output = log.read_text(encoding="utf-8", errors="replace")
                        print(output[-6000:], file=sys.stderr)
                        raise RuntimeError("portable launcher exited before readiness")
                    try:
                        with urllib.request.urlopen(
                            f"http://127.0.0.1:{port}/", timeout=1
                        ) as response:
                            if response.status == 200:
                                ready = True
                                break
                    except (OSError, urllib.error.URLError):
                        time.sleep(0.1)
                if not ready:
                    output = log.read_text(encoding="utf-8", errors="replace")
                    print(output[-4000:], file=sys.stderr)
                    raise TimeoutError("portable launcher did not become ready within 90 seconds")
                elapsed_ms = (time.perf_counter() - started) * 1000
            finally:
                stop_tree(process)
        baseline = json.loads(args.baseline.read_text(encoding="utf-8")) if args.baseline.is_file() else {}
        receipt = {
            "status": "pass" if elapsed_ms <= 15000 else "target-missed",
            "measuredAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "coldMs": round(elapsed_ms, 1),
            "coldSeconds": round(elapsed_ms / 1000, 3),
            "targetMs": 15000,
            "method": "fresh isolated data directory; template integrity check; 11 PBKDF2 demo identities; verified materialized WAR tree or extraction fallback; H2, RMI and Spring readiness",
            "before": {
                "coldMs": baseline.get("coldMs"),
                "coldSeconds": baseline.get("coldSeconds"),
                "sourceCommit": baseline.get("commit"),
            },
            "environment": {
                "os": platform.system(),
                "osRelease": platform.release(),
                "architecture": platform.machine(),
                "python": platform.python_version(),
                "java": subprocess.run(["java", "-version"], capture_output=True, text=True, check=True).stderr.splitlines()[0],
            },
            "artifacts": {
                "warSha256": digest(war),
                "h2Sha256": digest(h2),
                "schemaSignature": json.loads(
                    (ROOT / "portable-template/manifest.json").read_text(encoding="utf-8")
                )["schemaSignature"],
            },
        }
        text = json.dumps(receipt, indent=2, ensure_ascii=False) + "\n"
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text, encoding="utf-8")
        print(text, end="")
    finally:
        shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    main()
