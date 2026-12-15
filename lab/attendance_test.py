"""Integration test on disposable H2 fixture #3 and #4 only; never print tokens."""
import argparse, concurrent.futures, json, pathlib, time, urllib.request, urllib.parse, urllib.error
p=argparse.ArgumentParser()
p.add_argument('--accounts',type=pathlib.Path,required=True)
p.add_argument('--ports',nargs=2,type=int,required=True)
opts=p.parse_args(); passwords=json.loads(opts.accounts.read_text()); sessions={};checks=[]
def check(label,ok):
    assert ok,label
    checks.append(label);print('PASS',label,flush=True)
def api(node,user,path,body=None):
    req=urllib.request.Request(f'http://127.0.0.1:{opts.ports[node]}/api/'+path,
        data=urllib.parse.urlencode(body).encode() if body is not None else None,
        headers={'Authorization':'Bearer '+sessions[user]} if user else {})
    try:r=urllib.request.urlopen(req,timeout=8)
    except urllib.error.HTTPError as e:r=e
    with r:return r.status,json.load(r),r.headers
for u in ['s001','s002','gate2','gate','club2','admin']:
    sessions[u]=api(0,None,'auth/login',dict(user=u,password=passwords[u]))[1]['token']
def call(node,user,op,id=3,**params):return api(node,user,'attendance/'+op,dict(id=id,**params))
def cfg(mode,show,start,stop):
    s=call(0,'club2','status')[1]
    return call(0,'club2','configure',mode=mode,register=0,entrance='North',revision=s['revision'],show=show,start=start,stop=stop)
def issue(user):return call(0,user,'issue',entrance='North')
def verify(n,u,mode,code,**extra):
    return call(n,u,'verify',**dict(dict(mode=mode,code=code,entrance='North'),**extra))
state=api(0,'s001','state')[1]
check('initial state contains no ticket credentials',all('token' not in t for t in state['mine']))
t=int(time.time())
check('organizer sets independent opening window',cfg('personal',t+4,t+4,t+220)[0]==200)
while int(time.time())<t+3:time.sleep(.025)
st,b,h=issue('s001')
check('one second before opening: exact safe fields, no store',b['serverTime']==t+3 and set(b)=={'status','serverTime','showAt'} and b['status']=='waiting' and 'no-store' in h['Cache-Control'])
while int(time.time())<t+4:time.sleep(.025)
old=None
for k in range(3):
    st,b,h=issue('s001');check('rotation '+str(k+1)+' issued bounded credential',st==200 and 0<b['validUntil']-b['serverTime']<=30)
    if old:
        check('previous rotation rejected on second node '+str(k),verify(1,'gate2','personal',old)[0]==400)
    old=b['code']
    if k<2:
        while time.time()<b['validUntil']+.05:time.sleep(.05)
check('foreign gate denied',verify(1,'gate','personal',old)[0]==403)
check('wrong entrance rejected',verify(1,'gate2','personal',old,entrance='South')[0]==400)
check('cross event rejected',verify(1,'gate','personal',old,id=4)[0]>=400)
check('legacy checkin disabled',api(1,'gate2','checkin?id=3',{'token':old})[0]==400)
check('student cannot operate projection',cfg('public',t,t,t+220)[0]==200 and issue('s001')[0]==403)
check('purpose switch invalidates prior personal code',verify(1,'s001','public',old)[0]==400)
# Avoid sending two checks at a rotation boundary.
if time.time()%30>27:time.sleep(3)
st,b,h=issue('gate2');assert st==200,b
code=b['code']
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    results=list(pool.map(lambda n:verify(n,'s001','public',code)[1],(0,1)))
check('concurrent two-node submissions yield one receipt',sorted(x['status'] for x in results)==['accepted','already'] and results[0]['receiptId']==results[1]['receiptId'])
check('same public challenge admits second student',verify(1,'s002','public',code)[1]['status']=='accepted')
receipt=call(1,'s001','status')[1]['receipt']
check('lost-response recovery reads original receipt',receipt[0]['id']==results[0]['receiptId'])
board=api(1,None,'board')[1]
a=next(e for e in board['events'] if e['id']==3)
check('entrance and public board reconcile',a['arrived']==2 and call(0,'gate2','status')[1]['entries'][0]['total']==2)
check('public board contains no challenge',code not in json.dumps(board))
check('unauthenticated display and student settings denied',call(1,None,'issue',entrance='North')[0] in (401,403) and call(1,'s001','configure')[0]==403)
check('closed rule enforced on second node',cfg('closed',t,t,t+220)[0]==200 and verify(1,'s002','public',code)[0]==400)
print(json.dumps(dict(checks=checks,ports=opts.ports,finished=time.time()),ensure_ascii=False))
