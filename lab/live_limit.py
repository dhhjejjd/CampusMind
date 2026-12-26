"""Exercise the anonymous /live endpoint in a disposable loopback Tomcat.

Build target/ROOT.war first. Requires the same Tomcat, H2 and psutil as
run_spring_checks.py, plus Node 22 or later. No external target is accepted.
"""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import run_spring_checks as fixture


def main():
    root = fixture.ROOT
    tomcat = Path(os.getenv("CM_TOMCAT", root / ".runtime/apache-tomcat-10.1.34")).resolve()
    h2 = Path(os.getenv("CM_H2", root / ".runtime/h2.jar")).resolve()
    for path in (tomcat / "conf/server.xml", h2, root / "target/ROOT.war"):
        if not path.is_file():
            raise FileNotFoundError(path)

    port, rmi, service = fixture.ports(3)
    keep = {"PATH", "JAVA_HOME", "SYSTEMROOT", "WINDIR", "LANG", "LC_ALL"}
    env = {k: os.environ[k] for k in os.environ if k.upper() in keep}
    with TemporaryDirectory(prefix="campus-live-") as tmp:
        base = Path(tmp)
        env.update(HOME=tmp, USERPROFILE=tmp, TEMP=tmp, TMP=tmp, TMPDIR=tmp,
                   NO_PROXY="*", PYTHONDONTWRITEBYTECODE="1",
                   CAMPUS_SECRET_DIR=str(base / "empty"),
                   CAMPUS_ATTENDANCE_ENV="synthetic", CAMPUS_LIVE_MAX_CONNECTIONS="16")
        args = ["--tomcat", tomcat, "--h2", h2, "--data", base / "fixture",
                "--bind-host", "127.0.0.1", "--port", port,
                "--rmi-port", rmi, "--rmi-service-port", service]
        with patch.dict(os.environ, env, clear=True), fixture.node(base, "live", args) as log:
            fixture.ready(f"http://127.0.0.1:{port}", log)
            subprocess.run(["node", Path(__file__).with_suffix(".cjs").resolve(), str(port)],
                           cwd=root, timeout=35, check=True)


if __name__ == "__main__":
    main()
