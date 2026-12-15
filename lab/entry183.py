"""Exercise new login and activity cards only inside a fresh local_run fixture."""
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import psutil
import plan_save175 as fixture


def verify(port, vault):
    fixture.require(vault.parent.name.startswith('cm175-') and port not in fixture.BLOCKED, 'isolated only')
    servers = []
    for child in psutil.Process().children(recursive=True):
        args = child.cmdline()
        if 'org.h2.tools.Server' in args and Path(args[args.index('-baseDir')+1]).resolve() == vault.parent.resolve():
            servers.append(args[args.index('-tcpPort')+1])
    servers = sorted(set(servers))  # Some Java shims start a second process with identical arguments.
    fixture.require(len(servers) == 1, 'one isolated database')
    jar = os.getenv('CM_H2', Path.home()/'.m2/repository/com/h2database/h2/2.2.224/h2-2.2.224.jar')
    for result in ('inserted=24 existing=0','inserted=0 existing=24'):
        actual = subprocess.check_output(['java','-Dfile.encoding=UTF-8','-cp',str(jar),'lab/Demo183.java',
                                          servers[0],'--apply'],timeout=25)
        fixture.require(result.encode() in actual, 'seed or duplicate check')
    env = dict(os.environ,CAMPUS_FIXTURE_PORT=str(port),CAMPUS_UI_ACCOUNTS=str(vault))
    subprocess.run(['node','lab/entry183.cjs'],env=env,timeout=110,check=True)


if __name__=='__main__':
    with patch.object(fixture,'checks',verify):
        fixture.isolated()
