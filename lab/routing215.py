"""Run only synthetic frozen queries. The paid arm is opt-in and never called by CI."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from frozen215 import cases,digest

PIN = '1fac54f7b441c2f5c4d71fe649ae4f265a16ca07106514351a3861e3f8e8fcfc'
WAR = '589c35db0592bc0f2cfb1296542282da098bc36d1e390de8211d704ff3e3a29b'
def require(test):
    if not test:
        raise ValueError('invalid baseline or incomplete results')

def execute(folder, rows, paid):
    cp=os.pathsep.join(str(folder/t) for t in ['','WEB-INF/classes','WEB-INF/lib/*'])
    servlet=Path(os.environ['TOMCAT_HOME'])/'lib/servlet-api.jar'
    require(servlet.is_file())
    cp+=os.pathsep+str(servlet)
    if not paid:
        src=Path('src/main/java/campus/service/HelpDiagnosis.java').read_text('utf8')
        require(sha256(src.encode()).hexdigest()=='372f86822ca806ec4af7dcaf077b1a7fe0b726af268b7f1f11bca77ae3ab452f')
        require(sha256(Path('src/main/java/campus/security/CloudGateway.java').read_text('utf8').encode()).hexdigest()=='7ddd93ab4614ce6d611322b2478766ac3958a8bab5c84bb385c259dcf859e1c7')
        path=folder/'HelpDiagnosis.java'
        path.write_text(src.replace('var response = HTTP.send','Route215.guard(request); var response = HTTP.send')
            .replace('if (response.statusCode()', 'Route215.meter(response); if (response.statusCode()')
            .replace('.connectTimeout(','.version(HttpClient.Version.HTTP_1_1).connectTimeout('),encoding='utf8')
        run(['javac','-proc:none','-encoding','UTF-8','-cp',cp,'-d',str(folder),'lab/Route215.java',str(path)],check=True)
    def shard(group):
        proc=run(['java','-Djdk.httpclient.disableRetryConnect=true','-Djdk.httpclient.enableAllMethodRetry=false','-cp',cp,'campus.Route215']+(['--paid'] if paid else []),
             input=''.join(i['text']+'\n' for i in group),encoding='utf8',capture_output=True,timeout=5400)
        require(proc.returncode==0)
        return proc.stdout.splitlines()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=6) as pool:
        lines=[line for log in pool.map(shard,[rows[i:i+50] for i in range(0,len(rows),50)]) for line in log]
    result=[]
    for line in lines:
        pick,mode,ns,sent,status,ip,op=line.split()
        require(mode in ('manual','rule','cloud') and pick in ('boundary','travel','containment','and','or','other'))
        result.append(dict(pick=pick,mode=mode,ns=int(ns),sent=int(sent),status=int(status),ip=int(ip),op=int(op)))
    require(len(result)==len(rows))
    return result

def score(rows,results):
    require(len(rows)==len(results) and len(rows)>0)
    tally=Counter()
    for r,out in zip(rows,results):
        if out['pick']=='other': tally['deferred']+=1
        elif out['pick']==r['gold']: tally['correct']+=1
        else:
            tally['misroute']+=1
            if r['gold']=='other': tally['false_positive']+=1
    ms=sorted(a['ns']/1e6 for a in results)
    other=sum(r['gold']=='other' for r in rows)
    return dict(n=len(rows),correct=tally['correct'],wrong=tally['misroute'],manual=tally['deferred'],
        correctRate=tally['correct']/len(rows),wrongRate=tally['misroute']/len(rows),manualRate=tally['deferred']/len(rows),
        unnecessary=tally['false_positive']/other if other else None,
        p50ms=ms[(len(ms)-1)//2],p95ms=ms[(95*len(ms)-1)//100],modes=dict(Counter(a['mode'] for a in results)))

def compare(rows,a,b):
    require(len(rows)==len(a)==len(b))
    def good(i,item):
        return item['pick']==rows[i]['gold']!='other'
    return dict(wins=[i for i in range(len(a)) if good(i,b[i]) and not good(i,a[i])],
                losses=[i for i in range(len(a)) if good(i,a[i]) and not good(i,b[i])],
                newErrors=[i for i,r in enumerate(rows) if b[i]['pick'] not in ('other',r['gold']) and a[i]['pick'] in ('other',r['gold'])])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('war',type=Path)
    parser.add_argument('receipt',type=Path)
    parser.add_argument('--paid-300',action='store_true')
    args=parser.parse_args()
    rows=cases()
    require(digest()==PIN and len(set(r['text'] for r in rows))==len(rows)==300)
    require(sha256(args.war.read_bytes()).hexdigest()==WAR)
    with args.receipt.open('x',encoding='utf8') as out,TemporaryDirectory() as tmp:
        folder=Path(tmp)
        with ZipFile(args.war) as archive:
            for member in archive.namelist():
                if member.startswith(('WEB-INF/classes/','WEB-INF/lib/')):
                    archive.extract(member,tmp)
        a=execute(folder,rows,False)
        evidence=dict(cases=PIN,war=WAR,scope='SYNTHETIC_ONLY',model='deepseek-v4-pro',
                      rules=score(rows,a),ai='NOT_RUN',invoice=None)
        b=None
        if args.paid_300:
            b=execute(folder,rows,True)
            evidence.update(ai=score(rows,b),paired=compare(rows,a,b),
                            verifiedModelOutputs=evidence_count(b),requests=sum(i['sent'] for i in b),
                            status=dict(Counter(i['status'] for i in b)),inputTokens=sum(i['ip'] for i in b),
                            outputTokens=sum(i['op'] for i in b),peakUpperCNY=sum(
                            (9*i['ip']+27*i['op'] if i['ip'] else i['sent']*45504) for i in b)/1e6)
        detail=[dict(index=i,family=r['family'],gold=r['gold'],a=a[i],b=b[i] if b else None) for i,r in enumerate(rows)]
        json.dump(dict(summary=evidence,detail=detail),out,indent=2)
        print(json.dumps(evidence))

def evidence_count(rows):
    return sum(i['mode']=='cloud' for i in rows)

if __name__=='__main__':
    main()
