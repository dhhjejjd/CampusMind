"""Launch the updated mobile home and route controls using a disposable H2 fixture."""
import os
import subprocess
from unittest.mock import patch

import plan_save175 as fixture


def check_home(port, vault):
    env = dict(os.environ, CAMPUS_FIXTURE_PORT=str(port), CAMPUS_UI_ACCOUNTS=str(vault))
    subprocess.run(["node", "lab/home249.cjs"], cwd=fixture.ROOT, env=env, timeout=110, check=True)


if __name__ == "__main__":
    with patch.object(fixture, "checks", check_home):
        fixture.isolated()
