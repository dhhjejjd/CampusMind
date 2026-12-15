from wish_http import *
import secrets
users=[]
for _ in range(2):
 user='buddy_'+uuid.uuid4().hex[:12];password=secrets.token_urlsafe(20);users.append(user)
 api('api/auth/register',fields=dict(user=user,password=password));tokens[user]=api('api/auth/login',fields=dict(user=user,password=password))['token']
a,b=users
def post(user,op,expect=200,**fields):return api('buddies.jsp',user,dict(action=op,**fields),expect)
def get(user):return api('buddies.jsp',user)
start=int(time.time())+86400
def profile(user,alias,offer,seek):post(user,'profile',alias=alias,topic='工作坊互助'+a,offer=offer,seek=seek,starts=start,ends=start+7200)
profile(a,'同学甲','摄影','剪辑');ck('未开启匹配的学生未被推荐',not get(a)['matches'])
profile(b,'同学乙','剪辑','摄影');m=get(a)['matches'][0];ck('匹配理由包含技能互补和时间交集',len(m['reasons'])==4 and not set(m)&{'student','starts','ends'})
post(a,'invite',peer=m['id']);team=get(b)['invites'][0]['id']
post(a,'accept',403,team=team);post(b,'accept',team=team);post(a,'task',team=team,assign='peer',body='整理拍摄素材')
task=get(b)['invites'][0]['tasks'][0];post(a,'finish',403,team=team,task=task['id']);post(b,'finish',team=team,task=task['id'])
ck('双方主动接受，只有负责人可完成任务',get(a)['invites'][0]['tasks'][0]['done']==1)
post(b,'leave',team=team);post(a,'task',400,team=team,body='已退出',assign='me');post(a,'block',peer=m['id'])
ck('退出后禁止写入；屏蔽后双方互不可见',not get(a)['matches'] and not get(b)['invites'])
for user in users:post(user,'disable')
print(json.dumps(dict(checks=checks),ensure_ascii=False,indent=2))
