"""Recompute the internal score totals and replay 184's fixed test populations."""
import csv
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
with (root / 'competition/score184.csv').open(encoding='utf-8') as f:
    rows = list(csv.reader(f))[1:]
limits = [(15,10),(15,5),(10,5),(20,30),(5,10),(7,7),(7,7),(6,6),(7,10),(8,10)]
if len(rows)!=10 or len({row[0] for row in rows})!=10:
    raise ValueError('expected ten distinct items')
totals=[0,0]
for row,(first,later) in zip(rows,limits):
    name,cap,a,cap2,b,evidence,next_test=row
    if not (name and evidence and next_test and int(cap)==first and int(cap2)==later and
            0<=int(a)<=first and 0<=int(b)<=later):
        raise ValueError(name)
    totals[0]+=int(a)
    totals[1]+=int(b)
text=(root / 'docs/NEXT184.md').read_text(encoding='utf-8')
for row in rows:
    if f'|{row[2]}/{row[1]}|{row[4]}/{row[3]}|' not in text:
        raise ValueError('check item against the decision memo: '+row[0])
if f'|合计|{totals[0]}/100|{totals[1]}/100|' not in text:
    raise ValueError('check reported scores')
result=json.loads(subprocess.check_output(['node','competition/planner/move184.cjs'],cwd=root,timeout=90))
for arm,counts in [('mandatory',(3990,3990,3990,0,0)),('optional',(4062,4062,4043,129,19))]:
    r=result[arm]['counts']
    if result['cases']!=1000 or r['needsRepair']!=427 or (
        r['maximum'],r['byTime'],r['byPreference'],r['timeTieLowerUtility'],r['preferenceLoss'])!=counts:
        raise ValueError('map or solver changed, re-evaluate and document '+arm)
print('PASS self-score arithmetic',totals,'paired synthetic venue changes',result['cases'])
