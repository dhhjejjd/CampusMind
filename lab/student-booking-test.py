"""Run on a disposable two-node teaching deployment; creates and closes dedicated test events."""
import concurrent.futures,json,os,pathlib,threading,time,uuid
import requests
a=os.environ['CAMPUS_URL'];b=os.environ['CAMPUS_PEER_URL']
pw=json.loads(pathlib.Path(os.environ['CAMPUS_TEST_CREDENTIALS']).read_text('utf8'))
out=pathlib.Path(os.environ['CAMPUS_EVIDENCE_DIR']);out.mkdir(parents=True,exist_ok=True)
checks={}; events=[]
def post(url,h,data):
    r=requests.post(url,headers=h,data=data,timeout=90);r.raise_for_status();return r.json()
def login(u):
    return {'Authorization':'Bearer '+post(a+'/api/auth/login',{},dict(user=u,password=pw[u]))['token']}
def create(title,start=None,place="田径场"):
    start=start or int(time.time())+86400*30+len(events)*7200
    id=post(a+'/api/create',club,dict(title=title,place=place,capacity=1,starts=start,ends=start+1800,deadline=start))['id'];events.append(id)
    post(a+'/api/submit',club,{'id':id});post(a+'/api/approve',admin,{'id':id});return id
def preview(h,id):
    thread=str(uuid.uuid4());r=requests.post(a+'/student-chat.jsp',headers=h,data=dict(thread=thread,seq=1,revision=0,requestId=str(uuid.uuid4()),q='帮我报名 #'+str(id)),timeout=90);r.raise_for_status()
    t=json.loads(r.text.strip().splitlines()[-1])['data'];assert t.get('booking',{}).get('status')=='pending',t
    return dict(thread=thread,seq=t['seq'],id=id),t['booking']['expires']
def tickets(h,id):
    r=requests.get(a+'/api/state',headers=h,timeout=10);r.raise_for_status();return [x for x in r.json()['mine'] if x['event_id']==id]
def join(url,h,data):return post(url+'/api/chatJoin',h,data)
def history(url,h,d):
    return requests.get(url+'/student-chat.jsp',headers=h,params={'thread':d['thread']},timeout=10).json()['turns'][0]['booking']
s1,s2,club,admin=map(login,['s001','s002','club','admin'])
try:
    e=create('校园夜跑 · 时效演练');old,until=preview(s1,e)
    race=create('校园晨跑 · 最后一席');one,_=preview(s1,race);two,_=preview(s2,race)
    assert not tickets(s1,race) and not tickets(s2,race);checks['两个预览均未写票']=True
    barrier=threading.Barrier(2)
    def compete(item):
        barrier.wait();return join(*item)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        results=list(pool.map(compete,[(a,s1,one),(b,s2,two)]))
    assert sorted(x['status'] for x in results)==['booked','full'],results
    all_tickets=tickets(s1,race)+tickets(s2,race);assert len(all_tickets)==1 and all_tickets[0]['state']=='booked'
    checks['双节点竞争最后一个正式席位']={'states':[x['status'] for x in results],'tickets':len(all_tickets),'waitlist':0}
    i=next(i for i,x in enumerate(results) if x['status']=='booked');win=[s1,s2][i];d=[one,two][i]
    receipt=join(b,win,d);assert receipt==results[i]==history(a,win,d);checks['重复确认与重新加载得到同一回执']=receipt
    assert requests.post(b+'/api/chatJoin',headers=[s2,s1][i],data=d,timeout=10).status_code==403
    assert requests.post(b+'/api/chatJoin',headers=club,data=d,timeout=10).status_code==403
    checks['其他学生与社团确认均拒绝']=True
    post(a+'/api/cancel',win,{'id':race});assert join(b,win,d)==receipt and not tickets(win,race)
    loser=[s1,s2][1-i];assert join(a,loser,[one,two][1-i])['status']=='full' and not tickets(loser,race)
    checks['退票后重放原确认未重新出票']=True
    changed=create('阅读交流 · 场次变更');p,_=preview(s1,changed);post(a+'/api/withdraw',club,{'id':changed});assert join(b,s1,p)['status']=='changed' and not tickets(s1,changed)
    checks['另一节点拒绝已取消场次']=True
    discard=create('阅读交流 · 放弃确认');p,_=preview(s1,discard);assert post(b+'/api/chatDismiss',s1,p)['status']=='dismissed' and join(a,s1,p)['status']=='dismissed' and not tickets(s1,discard)
    checks['放弃后不能确认']=True
    double=create('技术讲座 · 同一报名重试');p,_=preview(s1,double);barrier=threading.Barrier(2)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        both=list(pool.map(compete,[(a,s1,p),(b,s1,p)]))
    assert both[0]==both[1] and both[0]['status']=='booked' and len(tickets(s1,double))==1
    checks['同一预览两节点同时确认']={'event':double,'sameReceipt':True,'ticket':both[0]['ticket']}
    blocked=create('技术讲座 · 资格复查');s999=login('s999');p,_=preview(s999,blocked)
    r=requests.post(b+'/api/chatJoin',headers=s999,data=p,timeout=15)
    assert r.status_code==400 and '资格' in r.json()['error'] and not tickets(s999,blocked)
    checks['报名资格服务拒绝不合格学生']=True
    slot=int(time.time())+86400*31;original=create('校园讲座 · 待确认场次',slot);p,_=preview(s1,original)
    overlaps=create('校园讲座 · 另一项行程',slot,'图书馆总馆');post(a+'/api/join',s1,{'id':overlaps})
    assert join(b,s1,p)['status']=='conflict' and not tickets(s1,original)
    checks['预览后新增冲突行程被确认端拦截']=True
    time.sleep(max(0,until-time.time()+0.3));end=time.time();assert join(b,s1,old)['status']=='expired' and not tickets(s1,e)
    checks['真实等待120秒后确认被拒绝']={'expires':until,'observed':end,'result':'expired'}
    (out/'双节点与时效.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),'utf8');print('PASS',len(checks))
finally:
    for id in events:
        requests.post(a+'/api/withdraw',headers=club,data={'id':id},timeout=10)
