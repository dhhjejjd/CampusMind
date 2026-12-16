"""Reject truncated or mixed run logs. Lightweight check, never starts a server."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path


def require(ok):
    if not ok:
        raise ValueError('incomplete or inconsistent load evidence')


def check(record,seconds,repeats,war):
    require(record['complete'] is True and record['restarted_peer_session'] is True)
    require(record['war']==war and len(war)==64)
    pairs=Counter((x['workers'],x['round']) for x in record['rounds'])
    require(pairs==Counter((w,i+1) for w in (20,50,100) for i in range(repeats)))
    total=0
    for x in record['rounds']:
        n=x['waves']*x['workers']
        require(x['seconds']>=seconds and x['all']['n']==n and x['waves']>0)
        require(x['sampled_child_rss_mib']>0)
        require(len(x['nodes'])==2 and sum(v['n'] for v in x['nodes'].values())==n)
        kinds=Counter()
        for key,count in x['codes'].items():
            node,rest=key.split('/',1)
            kind,code=rest.rsplit('/',1)
            require(node in ('0','1') and code=='200' and type(count) is int and count>0)
            kinds[kind]+=count
        require(kinds==Counter({'board':n*7//10,'ack':n//10,'attendance/manual':n//10,'state':n//10}))
        for v in [x['all'],*x['nodes'].values()]:
            require(math.isfinite(v['p99_ms']) and 0<=v['p95_ms']<=v['p99_ms'])
            require(math.isfinite(v['qps']) and v['qps']>0)
        total+=n
    return total


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('log',type=Path)
    p.add_argument('sha256')
    p.add_argument('--smoke',action='store_true')
    a=p.parse_args()
    record=json.loads(a.log.read_text('utf-8-sig').splitlines()[-1])
    print('PASS',check(record,0 if a.smoke else 600,1 if a.smoke else 3,a.sha256),
          'requests', 'SMOKE' if a.smoke else 'FULL')
