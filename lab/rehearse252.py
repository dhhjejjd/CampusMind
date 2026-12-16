"""Run independent synthetic demonstrations, preserving failed attempts, never live users."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
SCENES={
    'normal':[['home249.py'],['mobile245.py','--isolated'],['practice248.cjs']],
    'capacity':[['mix247.py']],
    'interruption':[['interrupt252.py'],['notice_ui186.py']]
}


def run(scene):
    war=ROOT/'target/ROOT.war'
    with war.open('rb') as f:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
    root=ROOT/'work'/'rehearsal252'/uuid.uuid4().hex
    root.mkdir(parents=True)
    summary=dict(scene=scene,synthetic=True,war=digest,started=datetime.now(timezone.utc).isoformat(),checks=[],passed=False)
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('CAMPUS_','DEEPSEEK','DIFY','AI_','OLLAMA','OPENAI'))}
    for key in ('CAMPUS_BROWSER','CAMPUS_ANDROID_TOOLS'):
        if key in os.environ:
            env[key]=os.environ[key]
    for check,*args in SCENES[scene]:
        start=time.monotonic()
        exe=['node'] if check.endswith('.cjs') else [sys.executable,'-B']
        log=root/(check+'.log')
        with log.open('wb') as out:
            cp=subprocess.run([*exe,'lab/'+check,*args],cwd=ROOT,env=env,stdout=out,stderr=subprocess.STDOUT)
        item=dict(test=check,code=cp.returncode,seconds=round(time.monotonic()-start,2),
                  sha256=hashlib.sha256(log.read_bytes()).hexdigest())
        summary['checks'].append(item)
        print(scene,check,cp.returncode,item['seconds'],flush=True)
        (root/'summary.json').write_text(json.dumps(summary),'utf8')
        if cp.returncode:
            raise SystemExit('failed, see work/rehearsal252/'+root.name)
    summary['passed']=True
    (root/'summary.json').write_text(json.dumps(summary,indent=2),'utf8')
    print('PASS synthetic',scene,root.name)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('scene',choices=[*SCENES,'all'])
    opt=cli.parse_args()
    for group in (SCENES if opt.scene=='all' else [opt.scene]):
        run(group)
