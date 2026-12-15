import requests,json,uuid,pathlib,os
a=os.environ.get('CAMPUS_URL','http://127.0.0.1:18088');b=os.environ['CAMPUS_PEER_URL']
out=pathlib.Path(os.environ.get('CAMPUS_EVIDENCE_DIR','student-chat-evidence'))
pw=json.loads(pathlib.Path(os.environ['CAMPUS_TEST_CREDENTIALS']).read_text())
def auth(u):
 r=requests.post(a+'/api/auth/login',data={'user':u,'password':pw[u]});r.raise_for_status();return {'Authorization':'Bearer '+r.json()['token']}
def get(base,h,**params):return requests.get(base+'/student-chat.jsp',headers=h,params=params)
student=auth('s001');other=auth('s002');staff=auth('club')
id=json.loads((out/'网页验收.json').read_text('utf8'))['thread']
turns=get(a,student,thread=id).json()['turns'];peer=get(b,student,thread=id).json()['turns'];assert turns==peer
t=turns[-1]
def send(h,base,data):
 r=requests.post(base+'/student-chat.jsp',headers=h,data=data,timeout=100);return r
req={'thread':id,'requestId':t['request_id'],'revision':2,'q':t['question']}
res=send(student,b,req);assert res.ok and json.loads(res.text)['data']==t
assert get(a,student,thread=id).json()['revision']==3
checks={'两台 Tomcat 读取相同的三轮记录':True,'同一请求在另一节点重试仍是原回复':True}
for title,h,code in [('另一学生读取对话',other,404),('社团账号进入学生助手',staff,403),('访客查询助手',{},403)]:
 r=get(b,h,thread=id);assert r.status_code==code,(title,r.text);checks[title]=code
id2=str(uuid.uuid4());rs=[]
def ask(q):
 data={'thread':id2,'requestId':str(uuid.uuid4()),'revision':len(rs),'q':q};r=send(student,b if len(rs)%2 else a,data);r.raise_for_status();last=json.loads(r.text.strip().splitlines()[-1]);assert last['type']=='done';rs.append(last['data']);return rs[-1]
t=ask('列出即将举办的活动');t=ask('改成只看明天的活动');import datetime
tom=(datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()+datetime.timedelta(days=1)).isoformat();assert t['facts'] and all(f['starts'].startswith(tom) for f in t['facts']);checks['跨节点追问仅看明天']=t['facts']
r=send(other,b,{'thread':str(uuid.uuid4()),'requestId':str(uuid.uuid4()),'revision':0,'q':'看看我的行程'});r.raise_for_status()
real=json.loads(r.text.strip().splitlines()[-1])['data'];own=requests.get(b+'/api/state',headers=other).json()['mine'];assert real['facts'] and all(f['id'] in {t['event_id'] for t in own} for f in real['facts'])
checks['有报名的学生查询本人行程']=real['facts']
before=requests.get(a+'/api/state',headers=student).json()['mine']
t=ask('看看我的行程');allowed={x['event_id'] for x in before};assert all(f['id'] in allowed for f in t['facts']);checks['本人行程']=t
t=ask('帮我报名第二场');after=requests.get(a+'/api/state',headers=student).json()['mine'];assert before==after;checks['提出报名后的回复及票据不变']=t['reply']
(out/'跨节点验收.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),'utf8');print(json.dumps(checks,ensure_ascii=False))
