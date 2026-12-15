"""Run local speech wiring against a fresh synthetic H2 database. No outside URL."""
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

sys.dont_write_bytecode = True
import plan_save175 as fixture


def verify(port, credentials):
    fixture.require(1024 < port < 65536 and port not in fixture.BLOCKED, "fixture port")
    fixture.require(credentials.parent.name.startswith("cm175-") and
                    credentials.name == "private-accounts.json", "synthetic vault")
    env = {key: val for key, val in os.environ.items() if not key.upper().startswith(
        ("CAMPUS_", "DEEPSEEK", "OPENAI", "OLLAMA", "DIFY", "CM_"))}
    if os.getenv("CAMPUS_BROWSER"):
        env["CAMPUS_BROWSER"] = os.environ["CAMPUS_BROWSER"]
    env.update(CAMPUS_FIXTURE_PORT=str(port), CAMPUS_UI_ACCOUNTS=str(credentials))
    subprocess.run(["node", "lab/voice_live183.cjs"], cwd=fixture.ROOT,
                   env=env, check=True, timeout=110)


if __name__ == "__main__":
    fixture.require(len(sys.argv) == 1, "external arguments unsupported")
    fixture.require(Path.cwd().resolve() == fixture.ROOT, "run from project root")
    with patch.object(fixture, "checks", verify):
        fixture.isolated()
