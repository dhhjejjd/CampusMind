"""Add a named demo cycle to one local preview. Re-run with the same private manifest to resume."""
import argparse,datetime as dt,json,time,requests
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--port',type=int,required=True,choices=[18088,18385])
p.add_argument('--accounts',type=Path,required=True)
p.add_argument('--manifest',type=Path,required=True)
p.add_argument('--apply',action='store_true',required=True)
args=p.parse_args()
base='http://127.0.0.1:'+str(args.port)
peer=base if args.port==18385 else 'http://127.0.0.1:18788'
pw=json.loads(args.accounts.read_text('utf-8-sig'))
tokens={}
def api(uid,path,fields=None,remote=False,image=None):
    if uid not in tokens:
        r=requests.post(base+'/api/auth/login',data={'user':uid,'password':pw[uid]},timeout=20)
        r.raise_for_status()
        tokens[uid]={'Authorization':'Bearer '+r.json()['token']}
    h=tokens[uid].copy()
    if image:h['Content-Type']='image/jpeg'
    r=requests.request('GET' if fields is None and not image else 'POST',(peer if remote else base)+path,headers=h,data=image or fields,timeout=25)
    if not r.ok:raise RuntimeError((uid,path,r.status_code,r.json().get('error') if 'json' in r.headers.get('Content-Type','') else 'request rejected'))
    if r.headers.get('content-type','').startswith('image/'):return r.content
    return r.json()
def board():
    return {e['id']:e for e in requests.get(peer+'/api/board',timeout=16).json()['events']}
f=args.manifest
tz=dt.timezone(dt.timedelta(hours=8))
now=dt.datetime.now(tz)
data=json.loads(f.read_text('utf8')) if f.exists() else {'port':args.port,'anchor':int(now.timestamp())//60*60,'events':{}}
assert data['port']==args.port
anchor=data['anchor']
day=dt.datetime.fromtimestamp(anchor,tz).replace(hour=0,minute=0,second=0)
def save():
    tmp=f.with_suffix('.writing')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
    tmp.replace(f)
def at(d,h):
    return int((day+dt.timedelta(days=d,hours=h)).timestamp())
# Demonstration slots, never impersonating the university's official calendar.
items=[
('羽毛球体验课','体育馆','gym-0','club',anchor+5400,16,'personal',['s001','s002']),
('青年学术讲座','讲堂群','lecture-0','club2',anchor+6300,40,'public',['s003']),
('校园接力跑','田径场','track-0','club',at(1,15),24,'open',[]),
('馆藏检索工作坊','图书馆总馆','catalog-0','club',at(2,15),1,'waiting',['s002','s003']),
('校园阅读会','图书馆东馆','reading-0','club2',at(3,16),1,'offer',['s002','s001']),
('能源科普讲座','南教楼','energy-0','club',at(4,14),32,'scheduled',[]),
('影像工作坊 · 光线与取景','南教楼','workshop-0','club',at(5,14),15,'pending',[]),
('春季摄影展 · 作品征集','图书馆总馆','photo-0','club',at(6,15),20,'draft',[])]
def run():
    save()
    for title,venue,art,owner,start,cap,kind,people in items:
        title=title+' · 演示'
        event=data['events'].get(kind)
        existing=[e for e in api(owner,'/api/state')['events'] if e['title']==title and e['owner']==owner]
        if not event:
            if existing:raise RuntimeError('Existing title outside manifest: '+title)
            if start<=time.time():raise RuntimeError('Expired schedule')
            eid=api(owner,'/api/create',dict(title=title,place=venue,starts=start,ends=start+3600,deadline=start-600,capacity=cap,offer_seconds=86400 if kind=='offer' else 0))['id']
            event=data['events'][kind]=dict(id=eid,title=title,place=venue,starts=start,owner=owner)
            save()
        eid=event['id']
        if event.get('done'):continue
        e=next(e for e in api(owner,'/api/state')['events'] if e['id']==eid)
        assert e['title']==title and e['place']==venue and e['owner']==owner
        covers=api(owner,'/compat/event-desk?op=covers')
        if not any(c['event_id']==eid for c in covers):
            img=Path(__file__).resolve().parents[1]/'src/main/webapp/assets/event-posters'/f'{art}.jpg'
            api(owner,f'/compat/event-desk?op=upload&id={eid}&version=',image=img.read_bytes())
        if kind!='draft' and e['phase']=='draft':
            api(owner,'/api/submit',dict(id=eid,revision=e['revision']))
        if kind not in ('draft','pending'):
            e=next(e for e in api('admin','/api/state')['events'] if e['id']==eid)
            if e['phase']=='pending':api('admin','/api/approve',dict(id=eid,revision=e['revision']))
            assert eid in board()
            if kind in ('personal','public','scheduled'):
                rule=api(owner,'/api/attendance/status',dict(id=eid))
                if not rule['revision']:
                    t=anchor-30 if kind!='scheduled' else start-900
                    api(owner,'/api/attendance/configure',dict(id=eid,mode='public' if kind=='public' else 'personal',entrance=venue+'入口',register=at(1,9) if kind=='scheduled' else anchor-120,show=t,start=t,stop=start+3000,revision=0))
            if kind=='offer' and board()[eid]['offered']:people=[]
            for uid in people:api(uid,'/api/join',dict(id=eid))
            if kind=='offer' and people:
                assert board()[eid]['waiting']==1
                api('s002','/api/cancel',dict(id=eid))
        event['done']=True
        save()
        print(kind,eid,flush=True)
    if not data.get('verified'):
        for mode,uid,gate in [('personal','s002','gate'),('public','s003','gate2')]:
            e=data['events'][mode]
            fields=dict(id=e['id'],entrance=e['place']+'入口',mode=mode)
            if not board()[e['id']]['arrived']:
                signed=api(uid if mode=='personal' else gate,'/api/attendance/issue',fields)
                assert signed['status']=='active'
                result=api(gate if mode=='personal' else uid,'/api/attendance/verify',dict(fields,code=signed['code']),True)
                assert result['status']=='accepted'
            assert board()[e['id']]['arrived']==1
            print('PASS',mode,'receipt and board')
        data['verified']=True
        save()
    rows=board()
    for kind,e in data['events'].items():
        if kind in ('draft','pending'):assert e['id'] not in rows;continue
        r=rows[e['id']]
        print(kind,r['registration_state'],r['booked'],r['waiting'],r['offered'],r['arrived'])
        assert api('s001','/compat/event-desk?op=image&id='+str(e['id']))[:2]==bytes.fromhex('ffd8')
try:run()
finally:
    for h in tokens.values():
        requests.post(base+'/api/auth/logout',headers=h,timeout=10)
