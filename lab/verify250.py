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
    require(record.get('failed_http',0)==0)
    require(record['complete'] is True and record['restarted_peer_session'] is True)
    require(record['war']==war and len(war)==64)
    pairs=Counter((x['workers'],x['round']) for x in record['rounds'])
    require(pairs==Counter((w,i+1) for w in (20,50,100) for i in range(repeats)))
    total=0
    for x in record['rounds']:
        n=x['waves']*x['workers']
        require(math.isfinite(x['seconds']) and x['seconds']>0 and x['seconds']>=seconds and x['all']['n']==n and x['waves']>0)
        require(math.isfinite(x['sampled_child_rss_mib']) and x['sampled_child_rss_mib']>0)
        require(len(x['nodes'])==2 and sum(v['n'] for v in x['nodes'].values())==n)
        retries=x.get('board_retries',0)
        require(type(retries) is int and 0<=retries<=n*7//10)
        state=x.get('state_retries',0)
        require(type(state) is int and 0<=state<=n//10)
        kinds=Counter()
        distribution=Counter()
        for key,count in x['codes'].items():
            node,rest=key.split('/',1)
            kind,code=rest.rsplit('/',1)
            require(node in ('0','1') and code=='200' and type(count) is int and count>0)
            kinds[kind]+=count
            distribution[node,kind]+=count
        for node in ('0','1'):
            require(sum(c for (server,op),c in distribution.items() if node==server)==x['nodes'][node]['n'])
        for op in kinds:
            require(abs(distribution['0',op]-distribution['1',op]) <= (0 if x['workers']%20==0 else x['waves']))
        require(kinds==Counter({'board':n*7//10,'ack':n//10,'attendance/manual':n//10,'state':n//10}))
        for v in [x['all'],*x['nodes'].values()]:
            require(math.isfinite(v['p99_ms']) and 0<=v['p95_ms']<=v['p99_ms'])
            require(math.isfinite(v['qps']) and v['qps']>0)
            # Both duration and throughput are rounded to two decimal places.
            if seconds:
                require(abs(v['qps']*x['seconds']-v['n']) <= .0051*(v['qps']+x['seconds']))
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
