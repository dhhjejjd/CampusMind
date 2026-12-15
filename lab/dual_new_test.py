from wish_http import *
import secrets
peer=os.environ['CAMPUS_WEB2_URL'];source=base
def role_api(path,t,grant='',fields=None):
 headers={'Authorization':'Bearer '+t,'X-Campus-Grant':grant}
 req=ur.Request(peer+'/'+path,up.urlencode(fields).encode() if fields!=None else None,headers=headers)
 try:
  with client.open(req,timeout=10) as r:return r.status
 except HTTPError as e:return e.code
u='delegate_'+uuid.uuid4().hex[:10];password=secrets.token_urlsafe(24);api('api/auth/register',fields=dict(user=u,password=password))
tokens['ops']=api('api/auth/login',fields=dict(user='operations',password=pw['operations']))['token']
api('api/auth/grant','ops',dict(user=u,role='club',scope='club',expires=int(time.time())+300))
tokens[u]=api('api/auth/login',fields=dict(user=u,password=password))['token'];grant=api('api/auth/me',u)['grants'][0]['gid'];event=int(os.environ['CAMPUS_ROOM_EVENT'])
ck('节点二接受本社团有效委托',role_api('canvas.jsp?event='+str(event),tokens[u],grant)==200)
api('api/auth/revoke','ops',dict(user=u,grant=grant))
ck('节点一撤权后节点二拒绝原筹备与模型请求',role_api('canvas.jsp?event='+str(event),tokens[u],grant)==403 and role_api('plan-ai.jsp',tokens[u],grant,dict(event=event,run=str(uuid.uuid4()),theme='摄影展览',people=12)) in [401,403,503])
ck('原委托不能访问新现场复盘服务',role_api('event-review.jsp?event='+str(event),tokens[u],grant)==403)
print(json.dumps(dict(nodes=2,scope='H2 shared primary',checks=checks),ensure_ascii=False,indent=2))
