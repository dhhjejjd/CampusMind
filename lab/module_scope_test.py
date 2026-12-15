"""Use only disposable local QA data. Verify delegation and natural activity cutoff."""
from wish_http import *
import secrets
for u in ['club','admin','operations','club2']:tokens[u]=api('api/auth/login',fields=dict(user=u,password=pw[u]))['token']
user='audit'+uuid.uuid4().hex[:10];password=secrets.token_urlsafe(22)
api('api/auth/register',fields=dict(user=user,password=password))
n=int(time.time());api('api/auth/grant','operations',dict(user=user,role='club',scope='club',expires=n+120))
tokens[user]=api('api/auth/login',fields=dict(user=user,password=password))['token'];grant=api('api/auth/me',user)['grants'][0]['gid']
def fixture(host):
    place='南教楼'
    eid=api('api/create',host,dict(title='QA-'+uuid.uuid4().hex,place=place,starts=n+5,ends=n+9,deadline=n+5,capacity=3))['id']
    api('api/submit?id='+str(eid),host,{});api('api/approve?id='+str(eid),'admin',{});return eid
one=fixture('club');two=fixture('club2')
def scoped(name,id):
    req=ur.Request(base+'/'+name+'.jsp?event='+str(id),headers={'Authorization':'Bearer '+tokens[user],'X-Campus-Grant':grant})
    try:
        with client.open(req) as resp:return resp.status
    except HTTPError as e:return e.code
for module in ['shifts','forum']:
    ck(module+' 授权负责人可打开本社团场次',scoped(module,one)==200)
    ck(module+' 非本社团场次拒绝',scoped(module,two)==403)
path='room.jsp?event='+str(one)
api(path,'club',dict(action='poll',prompt='投票',a='甲',b='乙'))
ck('活动截止前投票开放',api(path)['poll'][0]['stage']=='open')
while time.time()<n+9.05:time.sleep(.05)
room=api(path);ck('未经人工结束，到点自动停止互动',not room['interactive'] and room['poll'][0]['stage']=='ended')
api(path,'club',dict(action='poll',prompt='投票',a='甲',b='乙'),400)
ck('到点后主办方不能新开投票',True)
print(json.dumps(dict(checks=checks),ensure_ascii=False,indent=2))
