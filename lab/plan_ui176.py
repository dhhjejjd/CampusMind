"""Run Edge against an isolated H2 instance. No existing server or accounts."""
import os,subprocess,sys
from unittest.mock import patch
sys.dont_write_bytecode=True
import plan_save175 as fixture

def browser(port,credentials):
    fixture.require(credentials.parent.name.startswith("cm175-") and port not in fixture.BLOCKED,"isolated fixture required")
    env=dict(os.environ,CAMPUS_FIXTURE_PORT=str(port),CAMPUS_UI_ACCOUNTS=str(credentials))
    subprocess.run(["node","lab/plan_ui176.cjs"],env=env,check=True,timeout=140,cwd=fixture.ROOT)

if __name__=="__main__":
    with patch.object(fixture,"checks",browser):
        fixture.isolated()
