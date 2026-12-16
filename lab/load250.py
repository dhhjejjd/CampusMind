"""Two disposable local JVMs, synthetic state only. Never accepts a target URL."""
import argparse
import concurrent.futures as futures
import hashlib
import json
import math
import os
import platform
import re
import tempfile
import time
from collections import Counter
from pathlib import Path

import psutil
import requests
import run_spring_checks as lab


def require(value, label):
    if not value:
        raise RuntimeError(label)


def profile(samples, seconds):
    counts = Counter((node,op,status) for node,op,status,_,_ in samples)
    def summarize(items):
        times = sorted(x[3] for x in items)
        return dict(n=len(times), qps=round(len(times)/seconds,2),
                    p95_ms=round(times[math.ceil(.95*len(times))-1],2),
                    p99_ms=round(times[math.ceil(.99*len(times))-1],2))
    return dict(all=summarize(samples),
                nodes={n:summarize([x for x in samples if x[0]==n]) for n in (0,1)},
                codes={'/'.join(map(str,k)):v for k,v in sorted(counts.items())})


def target_node(i):
    # Rotate the ten-request pattern. A fixed index parity pins all acknowledgements
    # for the same user to one server and measures its per-user limiter instead.
    return (i + i // 10) % 2


def exercise(urls,accounts,duration,rounds,report):
    headers={}
    def call(user, api, data=None, node=0):
        res=requests.request('GET' if data is None else 'POST',urls[node]+'/api/'+api,
                             headers=headers.get(user),data=data,timeout=15)
        require(res.ok,api.split('?')[0]+' '+str(res.status_code))
        return res.json()
    for uid in ('admin','club','club2','gate','s001','s002'):
        auth=call(None,'auth/login',{'user':uid,'password':accounts[uid]})
        headers[uid]={'Authorization':'Bearer '+auth['token']}
    impact=call('club2','venueImpact?id=3&revision=1&needs=投影')
    row=next(r for r in impact['scenarios'] if r['canPreview'] and not r['blockers'])
    pre=call('club2','venuePreview?id=3',dict(venue=row['venueId'],venueVersion=row['venueVersion'],revision=1,needs='投影'))
    call('club2','venueSubmit?id=3',dict(preview=pre['preview']))
    batch=next(x['id'] for x in call('admin','state')['changes'] if x['event_id']==3 and x['status']=='pending')
    call('admin','venueApprove?id=3',dict(batch=batch))
    notice=call('s001','state')['moveTasks'][0]['notice']
    seq=0
    for vu in (20,50,100):
        for run in range(rounds):
            seq+=1
            start=int(time.time())+86400+seq*7200
            eid=call('club','create',dict(place='体育馆',title='体育馆单人训练体验',capacity=1,starts=start,ends=start+1800))['id']
            for role,op in [('club','submit'),('admin','approve')]:
                call(role,op,dict(id=eid))
            def book(i):
                return call(('s001','s002')[i],'join',dict(id=eid),i)['ticketState']
            with futures.ThreadPoolExecutor(2) as pool:
                states=list(pool.map(book,[0,1]))
            require(sorted(states)==['booked','waiting'],'one seat must have exactly one owner')
            winner=('s001','s002')[states.index('booked')]
            rule=call('admin','attendance/status',dict(id=eid))
            now=rule['serverTime']
            call('admin','attendance/configure',dict(id=eid,mode='personal',revision=rule['revision'],entrance='体育馆入口',
                                                   register=now-60,show=now-30,start=now-20,stop=now+duration+3600))
            checkin=dict(id=eid,student=winner,reason='设备故障',entrance='体育馆入口')
            # Drop the first result deliberately. The peer must return the existing receipt.
            call('gate','attendance/manual',checkin)
            original=call('gate','attendance/manual',checkin,1)
            require(original['status']=='already','lost acknowledgement replay')
            ops=[('board',None,None)]*7+[('ack?id=3','s001',dict(notice=notice)),
                 ('attendance/manual','gate',checkin),('state',winner,None)]
            def one(i):
                node=target_node(i)
                api,user,data=ops[i%10]
                begin=time.monotonic()
                recovery=None
                try:
                    res=requests.request('POST' if data else 'GET',urls[node]+'/api/'+api,headers=headers.get(user),data=data,timeout=12)
                    recovery=next((k for k in ("board","state") if res.headers.get(f"X-{k}-Retry")=="1"),None)
                    status=res.status_code
                    if data is checkin and res.ok:
                        require(res.json().get('receiptId')==original['receiptId'] and res.json()['status']=='already','second receipt')
                except requests.RequestException:
                    status=0
                return node,api.split('?')[0],status,(time.monotonic()-begin)*1000,recovery
            begin=time.monotonic()
            samples=[]
            peak=0
            proc=psutil.Process()
            def usage():
                total=0
                for child in proc.children(recursive=True):
                    try:
                        total+=child.memory_info().rss
                    except psutil.NoSuchProcess:
                        continue
                return total
            wave=0
            with futures.ThreadPoolExecutor(vu) as pool:
                while True:
                    samples.extend(pool.map(one,range(wave*(vu+1),wave*(vu+1)+vu)))
                    wave+=1
                    peak=max(peak,usage())
                    if time.monotonic()-begin>=duration:break
                    time.sleep(min(vu/24,max(0,begin+duration-time.monotonic())))
            elapsed=time.monotonic()-begin
            for i in (0,1):
                board=next(x for x in call(None,'board',node=i)['events'] if x['id']==eid)
                require(board['arrived']==1,'wrong board count')
                entries=call('gate','attendance/status',dict(id=eid),i)['entries']
                require(sum(int(x['total']) for x in entries)==1,'wrong entrance count')
                current=next(x for x in call('admin','state',node=i)['changes'] if x['id']==batch)
                require(current['acknowledged']==1,'duplicate move acknowledgement')
            result=dict(board_retries=sum(x[4]=="board" for x in samples),
                        state_retries=sum(x[4]=="state" for x in samples),sampled_child_rss_mib=round(peak/1048576,1),workers=vu,round=run+1,seconds=round(elapsed,2),waves=wave,**profile(samples,elapsed))
            report['rounds'].append(result)
            print(json.dumps(result,sort_keys=True),flush=True)
            # Keep the failed wave visible. Complete other samples only while the
            # independent business reconciliation above still holds.
            report['failed_http']+=sum(x[2]!=200 for x in samples)
    return headers['s001']


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--seconds',type=int,choices=(0,10,600),default=0)
    cli.add_argument('--rounds',type=int,choices=(1,3),default=1)
    args=cli.parse_args()
    report=dict(platform=platform.system(),cpu=os.cpu_count(),memoryMiB=psutil.virtual_memory().total//1048576,
                war=hashlib.sha256((lab.ROOT/'target/ROOT.war').read_bytes()).hexdigest(),rounds=[],complete=False,failed_http=0)
    tomcat=os.environ['CM_TOMCAT']
    h2=os.environ['CM_H2']
    for k in list(os.environ):
        if k.upper().startswith(('CAMPUS_','DEEPSEEK','CM_','OPENAI','AI_','DIFY','OLLAMA')):
            del os.environ[k]
    a,b,rmi,svc=lab.ports(4)
    args0=['--tomcat',tomcat,'--h2',h2,'--rmi-port',rmi,'--rmi-service-port',svc]
    urls=[f'http://127.0.0.1:{port}' for port in (a,b)]
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        os.environ.update(CAMPUS_SECRET_DIR=str(root/'empty'),CAMPUS_ATTENDANCE_ENV='synthetic250')
        with lab.node(root,'one',args0+['--port',a,'--data',root/'a']) as log:
            lab.ready(urls[0],log)
            shared=re.search(r'TCP server running at tcp://[^: ]+:(\d+)',log.read_text('utf8',errors='replace'))[1]
            second=args0+['--second','--shared-h2-port',shared,'--port',b,'--data',root/'b']
            try:
                with lab.node(root,'two',second) as log2:
                    lab.ready(urls[1],log2)
                    auth=exercise(urls,json.loads((root/'a/private-accounts.json').read_text('utf8')),args.seconds,args.rounds,report)
                require(requests.get(urls[0]+'/api/state',headers=auth,timeout=10).ok,'surviving session')
                with lab.node(root,'rejoin',second) as log3:
                    lab.ready(urls[1],log3)
                    require(requests.get(urls[1]+'/api/state',headers=auth,timeout=10).ok,'restored session')
                    report['restarted_peer_session']=True
                require(report['failed_http']==0,'non-success HTTP result')
                report['complete']=True
            finally:
                print(json.dumps(report,sort_keys=True))


if __name__=='__main__':
    main()
