from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent))
from ai_gate287 import cases,digest,score,PIN
gold=cases(Path(__file__).parent/'blind274/cases.jsonl',PIN)
def row(i, label='other'):
 c=gold[i]
 return {'id':c['id'],'textHash':digest(c['text'].encode()),'ns':{k:100+i for k in ('rules','ai','hybrid')},'rules':label,'ai':label,'hybrid':label}
base={'corpus':PIN,'rows':[row(i) for i in range(100)]}
assert score(base,gold,PIN)['ai']['coverage']==0
for bad in (
 lambda d:dict(d,corpus='wrong'),
 lambda d:dict(d,rows=[dict(d['rows'][0],textHash='wrong'),*d['rows'][1:]]),
 lambda d:dict(d,rows=[d['rows'][0],*d['rows'][:-1]]),
 lambda d:{'corpus':PIN,'rows':d['rows'][:-1]},
 lambda d:{'corpus':PIN,'rows':[dict(x) for x in reversed(d['rows'])]},
 lambda d:{'corpus':PIN,'rows':[dict(x,ai='bad') if i==0 else x for i,x in enumerate(d['rows'])]},
 lambda d:{'corpus':PIN,'rows':[dict(x,ns={**x['ns'],'ai':0}) if i==0 else x for i,x in enumerate(d['rows'])]},
):
 try:score(bad(base),gold,PIN)
 except ValueError:continue
 raise AssertionError('negative control accepted')
from ai_gate287 import parse
try:
 parse('{"ai":"and","ai":"or"}')
except ValueError:pass
else:raise AssertionError("duplicate key accepted")
print('PASS holdout rejects missing, reordered, invalid and zero-timing responses')
