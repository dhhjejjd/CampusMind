"""Offline row-wise independent count and disagreement audit. No model access."""
from pathlib import Path
import json
from frozen215 import cases,digest

def check(value):
    if not value:
        raise ValueError("invalid synthetic evidence")

data=json.loads(Path(__file__).with_name("routing215.synthetic.json").read_text())
s,rows=data["summary"],data["detail"]
check(digest()==s['cases'] and len(rows)==len(cases())==300)
for i,(r,t) in enumerate(zip(rows,cases())):
    check(r["index"]==i and (r["gold"],r["family"])==(t["gold"],t["family"]))
    check(r['a']['sent']==0 and r['b']['sent']==1 and r['b']['status']==200)
    check(0<r["b"]["ip"]<=4096 and 0<r["b"]["op"]<=320)
for arm,key in [('a','rules'),('b','ai')]:
    deferred=[r for r in rows if r[arm]['pick']=='other']
    correct=[r for r in rows if r not in deferred and r[arm]['pick']==r['gold']]
    check([len(correct),len(deferred),300-len(correct)-len(deferred)]==[s[key][m] for m in ['correct','manual','wrong']])
    check(all(r in deferred for r in rows if r['gold']=='other'))
    check(sorted(r[arm]['ns'] for r in rows)[284]/1e6==s[key]['p95ms'])
for a,b,key in [('a','b','losses'),('b','a','wins')]:
    ids=[r['index'] for r in rows if r['gold']!='other' and r[a]['pick']==r['gold'] and r[b]['pick']!=r['gold']]
    check(ids==s['paired'][key])
check([r['index'] for r in rows if r['a']['pick'] in {'other',r['gold']} and r['b']['pick'] not in {'other',r['gold']}]==s['paired']['newErrors'])
check(sum(r['b']['ip']*9+r['b']['op']*27 for r in rows)/1e6==s['peakUpperCNY'])
print('PASS 300 synthetic pairs, decisions, P95, losses and metered upper estimate')
