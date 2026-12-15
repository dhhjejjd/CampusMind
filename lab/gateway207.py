"""Check Nginx parsing without an application stack or real service credentials."""
import argparse
import re
import subprocess
import tempfile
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
}


def diagnostic(raw):
    # Never print source lines, identifiers supplied by requests or unfiltered logs.
    kinds = set()
    for line in raw.lower().splitlines():
        number = re.search(r"(?:nginx|check)\.conf:(\d{1,5})\b", line)
        for token, category in ERRORS.items():
            if token in line:
                kinds.add(category + (" at line " + number[1] if number else ""))
    return ", ".join(sorted(kinds)) or "no recognized diagnostic"


def capture(args, cwd):
    return subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace", timeout=150)


def diagnose():
    base = ["docker", "compose", "--env-file", ".private/compose.env", "-p", "zhixing_campus"]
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
            test = capture(cmd, root)
            if test.returncode:
                raise SystemExit(f"Nginx {strategy} exit {test.returncode}: {diagnostic(test.stdout)}")
            print("PASS nginx -t", strategy)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--docker", action="store_true")
    mode.add_argument("--nginx", type=Path)
    mode.add_argument("--diagnose", action="store_true")
    args = parser.parse_args()
    if args.diagnose:
        diagnose()
    else:
        check(args.nginx)
