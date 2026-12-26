"""Check Nginx parsing without an application stack or real service credentials."""
import argparse
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from balancer import POLICIES, render

ROOT = Path(__file__).resolve().parents[1]
ERRORS = {
    "directive is duplicate": "duplicate-directive",
    "host not found in upstream": "upstream-dns",
    "permission denied": "permission",
    "address already in use": "bind",
    "unknown directive": "unknown-directive",
    "connection refused": "upstream-down",
    "upstream timed out": "upstream-timeout",
    "cannot allocate memory": "memory",
    "poolinitializationexception": "database-pool",
    "communications link failure": "database-connection",
    "access denied for user": "database-login",
    "classnotfoundexception": "missing-class",
    "noclassdeffounderror": "missing-dependency",
    "pull access denied": "image-access",
    "manifest unknown": "image-missing",
    "cannot connect to the docker daemon": "docker-runtime",
    "is the docker daemon running": "docker-runtime",
    "tls handshake timeout": "docker-runtime",
    "temporary failure in name resolution": "docker-runtime",
    "network is unreachable": "docker-runtime",
    "connection reset by peer": "docker-runtime",
}
RETRYABLE_DOCKER = (
    "cannot connect to the docker daemon", "is the docker daemon running",
    "tls handshake timeout", "temporary failure in name resolution",
    "network is unreachable", "connection reset by peer",
    "toomanyrequests", "i/o timeout",
)
FATAL_DOCKER = (
    "manifest unknown", "pull access denied", "unauthorized",
    "permission denied", "invalid reference", "repository does not exist",
)


def diagnostic(raw):
    # Never print source lines, identifiers supplied by requests or unfiltered logs.
    kinds = set()
    for line in raw.lower().splitlines():
        number = re.search(r"(?:nginx|check)\.conf:(\d{1,5})\b", line)
        for token, category in ERRORS.items():
            if token in line:
                kinds.add(category + (" at line " + number[1] if number else ""))
    return ", ".join(sorted(kinds)) or "no recognized diagnostic"


def retryable_docker_failure(returncode, raw):
    """Return true only for Docker 125 failures that can safely be retried.

    Nginx syntax and upstream configuration errors deliberately stay fail-fast.
    """
    if returncode != 125:
        return False
    text = raw.lower()
    if any(token in text for token in FATAL_DOCKER):
        return False
    return any(token in text for token in RETRYABLE_DOCKER)


def capture(args, cwd):
    return subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace", timeout=150)


def compose_project_name():
    project = os.environ.get("COMPOSE_PROJECT_NAME", "zhixing_campus")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", project):
        raise SystemExit("invalid compose project name")
    return project


def ci_network(run_id):
    """Return one deterministic /24 for this GitHub run without a fixed gateway IP."""
    value = int(run_id)
    if value < 1:
        raise SystemExit("invalid GitHub run id")
    subnet = f"192.168.{value % 250 + 1}.0/24"
    return {
        "CAMPUS_SUBNET": subnet,
        "CAMPUS_TRUSTED_PROXY_IPS": f"127.0.0.1,::1,{subnet}",
    }


def run_with_retry(cmd, cwd, sleeper=time.sleep):
    """Run a Docker-backed Nginx check at most three total attempts."""
    attempts = 0
    test = None
    for delay in (0, 1, 3):
        if delay:
            sleeper(delay)
        attempts += 1
        test = capture(cmd, cwd)
        if test.returncode == 0 or not retryable_docker_failure(test.returncode, test.stdout):
            break
    return test, attempts


def diagnose():
    base = ["docker", "compose", "--env-file", ".private/compose.env", "-p", compose_project_name()]
    for service in ("gateway", "frontend", "web1", "web2", "eligibility", "primary"):
        info = capture([*base, "ps", "-a", "-q", service], ROOT)
        state = "unavailable"
        if re.fullmatch("[a-f0-9]{12,64}", info.stdout.strip()):
            status = capture(["docker", "inspect", "--format",
                              "{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}}",
                              info.stdout.strip()], ROOT).stdout.strip()
            if re.fullmatch(r"(?:created|running|restarting|exited|dead|paused|removing) \d{1,5} (?:true|false)", status):
                state = status
        logs = capture([*base, "logs", "--no-color", "--tail", "100", service], ROOT)
        print(service, "status/exit/OOM:", state, diagnostic(logs.stdout))


def check(executable):
    template = (ROOT / "nginx.conf").read_text("utf8")
    for strategy in POLICIES:
        config = render(template, strategy)
        with tempfile.TemporaryDirectory(prefix="gateway207-") as tmp:
            root = Path(tmp)
            cfg = root / "check.conf"
            if executable:
                for d in ["logs", "temp"]:
                    (root / d).mkdir()
                # The Windows binary omits the Linux stub_status module.
                config = "\n".join(row for row in config.splitlines() if "stub_status;" not in row)
                config = config.replace("/tmp/campus-", "temp/campus-")
                config = config.replace("/var/log/nginx/access.log", "logs/access.log")
                config = config.replace("web1:8080", "127.0.0.1:18001").replace("web2:8080", "127.0.0.1:18002")
                cmd = [str(executable.resolve()), "-p", root.as_posix() + "/", "-c", "check.conf", "-t"]
            else:
                cmd = ["docker", "run", "--rm", "--network", "none", "--user", "101:101",
                       "--add-host", "web1:127.0.0.1", "--add-host", "web2:127.0.0.2",
                       "-v", str(cfg) + ":/etc/nginx/nginx.conf:ro", "nginx:1.28.0-alpine", "nginx", "-t"]
            cfg.write_bytes(config.encode())
            cfg.chmod(0o644)
            test, attempts = run_with_retry(cmd, root) if not executable else (capture(cmd, root), 1)
            if test.returncode:
                label = diagnostic(test.stdout)
                if label == "no recognized diagnostic" and not executable and test.returncode == 125:
                    label = "docker-runtime"
                raise SystemExit(f"Nginx {strategy} exit {test.returncode} after {attempts} attempt(s): {label}")
            print("PASS nginx -t", strategy)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--docker", action="store_true")
    mode.add_argument("--nginx", type=Path)
    mode.add_argument("--diagnose", action="store_true")
    mode.add_argument("--ci-network", metavar="RUN_ID")
    args = parser.parse_args()
    if args.diagnose:
        diagnose()
    elif args.ci_network is not None:
        for key, value in ci_network(args.ci_network).items():
            print(f"{key}={value}")
    else:
        check(args.nginx)
