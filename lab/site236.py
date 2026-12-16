"""Prepare independent Compose configurations only. Never call the single-site deploy script."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
PORTS = {"gateway": 80, "prometheus": 9090, "grafana": 3000}


def enforce(condition, message):
    if not condition:
        raise ValueError(message)


def plan(site, slot, source):
    enforce(bool(re.fullmatch("[a-z][a-z0-9]{1,19}", site)), "invalid school code")
    enforce(type(slot) is int and 0 <= slot < 1000, "slot must be 0..999")
    project = "cm236_" + site
    source = source.replace("${CAMPUS_AI_MODELS:-./.private/models}", f"./.private/sites236/{site}/models")
    source = source.replace("${CAMPUS_NGINX_CONFIG:-./nginx.conf}", "./nginx.conf")
    config = yaml.safe_load(source)
    enforce(not ({"name", "include", "configs", "secrets"} & config.keys()), "unsupported global resource")
    config["name"] = project
    networks = config["networks"]
    networks.setdefault("default", {})
    for group in ("networks", "volumes"):
        for key, settings in config[group].items():
            enforce(settings in ({}, {"internal": True}), "shared or custom resource")
            settings["name"] = project + "_" + key
    services = config["services"]
    enforce(PORTS.keys() <= services.keys(), "missing gateway or monitoring")
    for name, service in services.items():
        enforce(not ({"container_name","network_mode","volumes_from","env_file","extends","external_links",
                      "privileged","devices","pid","ipc","links","develop"} & service.keys()), "shared service")
        if name in PORTS:
            public = 24000 + 3 * slot + list(PORTS).index(name)
            service["ports"] = [f"127.0.0.1:{public}:{PORTS[name]}"]
        else:
            enforce("ports" not in service, "unexpected published port")
        for mount in service.get("volumes", []):
            enforce(isinstance(mount, str), "unexpected mount type")
            src = mount.split(":")[0]
            if src in config["volumes"]:
                continue
            enforce(src.startswith("./") and ".." not in src and "$" not in src and
                    mount.endswith(":ro"), "unscoped or writable bind mount")
            enforce(not src.startswith("./.private/") or src == f"./.private/sites236/{site}/models",
                    "cross-site private mount")
    return config


def create(site, slot, root=ROOT):
    config = plan(site, slot, (root / "compose.yaml").read_text("utf8"))
    base = root / ".private" / "sites236"
    enforce(base.resolve() == base, "site directory must not be redirected")
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    folder = base / site
    folder.mkdir(mode=0o700)
    try:
        with (base / f"slot-{slot}").open("x", encoding="ascii") as owner:
            owner.write(site)
    except FileExistsError:
        folder.rmdir()
        raise ValueError("slot already reserved")
    # Fail closed on partial creation. A reserved slot may not be silently reused.
    (folder / "models").mkdir(mode=0o700)
    secret = folder / "compose.env"
    subprocess.run([sys.executable, str(root / "lab/create_env.py"), str(secret)], check=True)
    if os.name == "posix":
        secret.chmod(0o600)
    with (folder / "compose.json").open("x", encoding="utf8") as output:
        json.dump(config, output, ensure_ascii=False, indent=2)
    (folder / 'env.sha256').write_text(hashlib.sha256(secret.read_bytes()).hexdigest(), encoding='ascii')
    return folder


def check(site, slot, root=ROOT):
    config = plan(site, slot, (root / "compose.yaml").read_text("utf8"))
    base = root / ".private" / "sites236"
    folder = base / site
    enforce(folder.resolve() == folder, "redirected site folder")
    enforce((base / f"slot-{slot}").read_text("ascii") == site, "slot owner mismatch")
    enforce(json.loads((folder / "compose.json").read_text("utf8")) == config, "config drift")
    env = folder / "compose.env"
    enforce(env.resolve() == env and env.stat().st_size > 0, "missing site settings")
    enforce(hashlib.sha256(env.read_bytes()).hexdigest() == (folder / "env.sha256").read_text("ascii"), "site settings changed")
    return config["name"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("create", "check"))
    parser.add_argument("site")
    parser.add_argument("slot", type=int)
    args = parser.parse_args()
    if args.mode == "create":
        create(args.site, args.slot)
    print(check(args.site, args.slot), "gateway", 24000 + 3 * args.slot, "configuration only")
