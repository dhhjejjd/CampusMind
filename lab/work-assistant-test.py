"""Five-role browser acceptance uses a disposable dataset and its private account file."""
import os,time,json,pathlib,requests
a=os.environ['CAMPUS_URL'];b=os.environ['CAMPUS_PEER_URL'];out=pathlib.Path(os.environ['CAMPUS_EVIDENCE_DIR'])
accounts=json.loads(pathlib.Path(os.environ['CAMPUS_TEST_CREDENTIALS']).read_text('utf8'));checks={}
def post(path,h,data):
 r=requests.post(a+'/api/'+path,headers=h,data=data,timeout=12);r.raise_for_status();return r.json()
def login(u):
 return {'Authorization':'Bearer '+post('auth/login',{},dict(user=u,password=accounts[u]))['token']}
def ask(base,h,q,refs=''):
 return requests.post(base+'/work-assistant.jsp',headers=h,data=dict(q=q,refs=refs),timeout=90)
def read(h,q,refs=''):
 r=ask(a,h,q,refs);r.raise_for_status();return r.json()
club,club2,admin,gate,gate2,student,system=map(login,['club','club2','admin','gate','gate2','s001','operations'])
def create(h,title,offset):
 start=int(time.time())+86400*(20+offset)
 return post('create',h,dict(title=title,place='图书馆总馆',capacity=5,starts=start,ends=start+1800,deadline=start))['id']
draft=create(club,'阅读工作坊 · 草案',1);outside=create(club2,'自然观察 · 社团草案',2)
pending=create(club2,'自然观察 · 待审批',3);post('submit',club2,{'id':pending})
live=create(club2,'自然观察 · 核验专场',4);post('submit',club2,{'id':live});post('approve',admin,{'id':live})
out.mkdir(parents=True,exist_ok=True)
fixtures={'draft':draft,'pending':pending,'live':live,'outside':outside}
(out/'测试场次.json').write_text(json.dumps(fixtures),'utf8')
def ids(result):return [r['id'] for r in result['rows']]
x=read(club,'哪些草稿还没提交？');assert draft in ids(x) and outside not in ids(x);checks['社团草稿只含本人社团']=ids(x)
x=read(club,'草案箱里还存着什么');assert x.get('tool')=='draft' and x['source']!='工作台查询' and draft in ids(x),x;checks['本机模型识别社团草案查询']=x['source']
assert read(club,'查看第一场详情',str(outside))['rows']==[]
x=read(admin,'哪些场次待审批？');assert pending in ids(x);checks['校方跨社团待审批清单']=ids(x)
assert live in ids(read(gate2,'哪些场次可核验？')) and live not in ids(read(gate,'哪些场次可核验？'))
checks['常设签到员仅见分配场次']=True
assert ask(a,student,'查看已发布场次').status_code==403 and ask(a,{},'查看已发布场次').status_code==403
for h in [club,admin,gate]:
 assert requests.post(b+'/student-chat.jsp',headers=h,data={},timeout=12).status_code==403
checks['学生访客与工作人员入口隔离']=True
post('auth/grant',system,dict(user='s002',role='gate',scope=live,expires=int(time.time())+300))
delegated=login('s002');me=requests.get(a+'/api/auth/me',headers=delegated).json();gid=next(g['gid'] for g in me['grants'] if g['role_name']=='gate')
delegated['X-Campus-Grant']=gid
assert ids(read(delegated,'查看可核验场次'))==[live];assert read(delegated,'查看第一场详情',str(draft))['rows']==[]
peer=ask(b,delegated,'查看可核验场次');assert peer.ok and ids(peer.json())==[live]
post('auth/revoke',system,dict(user='s002',grant=gid));assert ask(b,delegated,'查看可核验场次').status_code==403
checks['临时签到员跨节点范围与撤权']=True
assert not read(admin,'帮我批准第一场',str(pending))['rows'] and pending in ids(read(admin,'哪些场次待审批？'))
checks['审批须经原工作台办理']=True
# Establish a nonzero board fact through the original registration and check-in workflow.
now=int(time.time());sample=post('create',club,dict(title='现场运动体验 · 问数验证',place='体育馆',capacity=1,starts=now+300,ends=now+2100,deadline=now+300))['id']
post('submit',club,{'id':sample});post('approve',admin,{'id':sample})
attendee=login('s003');post('join',attendee,{'id':sample});post('join',student,{'id':sample})
rule=post('attendance/status',club,{'id':sample});start=rule['serverTime']
post('attendance/configure',club,dict(id=sample,revision=rule['revision'],mode='personal',entrance='主入口',register=0,show=start,start=start,stop=start+120))
code=post('attendance/issue',attendee,dict(id=sample,entrance='主入口'))['code']
post('attendance/verify',gate,dict(id=sample,entrance='主入口',mode='personal',code=code));del code
board=requests.get(b+'/api/board',timeout=15).json()['events'];snapshot=next(r for r in board if r['id']==sample)
assert snapshot['arrived']==1 and snapshot['waiting']==1
checks['跨节点公开快照来自实际报名和签到']={'event':sample,'arrived':1,'waiting':1}
(out/'角色与模型验收.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),'utf8');print('PASS',len(checks))

