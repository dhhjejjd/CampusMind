"""Strict holdout score gate. Never calls a model and never treats a development replay as a blind result."""
import argparse,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CORPUS=ROOT/'lab/blind274/cases.jsonl'

def cases(): return [json.loads(x) for x in CORPUS.read_text('utf8').splitlines() if x.strip() and json.loads(x).get('task')=='semantic']
def digest(): return hashlib.sha256(CORPUS.read_bytes()).hexdigest()
def score(rows):
    gold=cases()
    if len(rows)!=len(gold): raise ValueError('response count differs from frozen holdout')
    out={}
    for arm in ('rules','ai','hybrid'):
        pred=[r.get(arm) for r in rows]
        if any(x not in {'boundary','containment','travel','and','or','other'} for x in pred): raise ValueError(f'invalid {arm} label')
        correct=sum(x==g['gold']['label'] for x,g in zip(pred,gold))
        wrong=sum(x not in (g['gold']['label'],'other') for x,g in zip(pred,gold))
        out[arm]={'correct':correct,'accuracy':correct/len(gold),'misroutes':wrong,'misroute_rate':wrong/len(gold),'manual':pred.count('other')}
    return out

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--responses',type=Path);ap.add_argument('--self-test',action='store_true');a=ap.parse_args()
    if a.self_test:
        try:score([{'rules':'other','ai':'bad','hybrid':'other'}]*len(cases()))
        except ValueError: print('PASS holdout rejects invalid labels and never fabricates AI score');return
        raise SystemExit('negative control accepted')
    if not a.responses: print(json.dumps({'status':'pending','reason':'independent cloud responses not supplied','corpus':digest()},ensure_ascii=False));return
    data=json.loads(a.responses.read_text('utf8'));print(json.dumps({'corpus':digest(),'scores':score(data['rows'])},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
