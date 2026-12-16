"""Exercise real browser network loss only inside a disposable local demo."""
import os
import subprocess
from unittest.mock import patch
import plan_save175 as fixture


def verify(port,vault):
    subprocess.run(['node','lab/interrupt252.cjs'],env=dict(os.environ,
        CAMPUS_FIXTURE_PORT=str(port),CAMPUS_UI_ACCOUNTS=str(vault)),timeout=110,check=True)


if __name__=='__main__':
    with patch.object(fixture,'checks',verify):
        fixture.isolated()
