from wish_http import *
for user in ['s001','s002','club','admin']:tokens[user]=api('api/auth/login',fields=dict(user=user,password=pw[user]))['token']
ident=str(uuid.uuid4());now=int(time.time());start=now+31*86400+uuid.uuid4().int%7000000
def post(action,user,expect=200,**fields):return api('wishes.jsp',user,dict(id=ident,action=action,**fields),expect)
def wish(user='s001'):return next(w for w in api('wishes.jsp',user) if w['id']==ident)
title='摄影工作坊 · 学生共创 '+ident[:5]
post('propose','s001',title=title,kind='工作坊',minimum_count=5,maximum_count=12,slot_a=start,slot_b=start+86400,cutoff=start-86400)
ck('学生提出需求',wish()['owner']==None)
for _ in range(2):api('wish-follow.jsp','s002',dict(id=ident,op='follow'))
ck('重复关注去重，其他学生看不到关注记录',sum(r['wish_id']==ident for r in api('wish-follow.jsp','s002'))==1 and all(r['wish_id']!=ident for r in api('wish-follow.jsp','s001')))
post('claim','s002',403);post('claim','club');ck('社团认领，学生不能代认领',wish()['owner']=='club')
for answer in ['maybe','yes','yes']:post('vote','s002',slot_no=1,answer=answer)
ck('改票与重复提交后仍仅一票',len(wish()['votes'])==1 and wish()['votes'][0]['total']==1)
post('report','s002',body='验收：检查可见范围');ck('举报仅管理员可见','reports' not in wish() and len(wish('admin')['reports'])==1)
params=dict(title=title,place='讲堂群',starts=start,ends=start+3600,capacity=12,deadline=start)
post('draft','club',400,**{**params,'capacity':13})
event=post('draft','club',**params)['event'];ck('场地及人数检查后创建关联草稿',wish()['phase']=='draft' and wish()['event_id']==event)
post('vote','s002',400,slot_no=2,answer='yes')
if os.environ.get('CAMPUS_MANUAL_PLAN')=='1':
    plan=dict(model='人工填写',draft=dict(agenda=['现场展示'],materials=['展板'],tasks=['安排展示桌']))
else:
    plan=api('plan-ai.jsp','club',dict(event=event,run=str(uuid.uuid4()),theme='摄影展览',people=12))
    ck('本地模型返回可编辑的筹备建议',bool(plan['draft']['tasks']))
doc=dict(goal=title,people=12,agenda='\n'.join(plan['draft']['agenda']),materials='\n'.join(plan['draft']['materials']),tasks=[dict(name=n,owner='',due='',priority='常规',done=False) for n in plan['draft']['tasks']])
req=ur.Request(base+'/preparation.jsp?id='+str(event)+'&revision=0',json.dumps(doc).encode(),headers={'Authorization':'Bearer '+tokens['club'],'Content-Type':'application/json','Idempotency-Key':str(uuid.uuid4())})
with client.open(req) as r: assert r.status==200
stored=api('preparation.jsp?id='+str(event),'club')
ck('采用建议后按版本存储真实筹备任务',json.loads(stored['versions'][0]['payload'])['tasks']==doc['tasks'])
api('api/submit?id='+str(event),'club',{});ck('提交后状态为待审批',wish()['phase']=='pending')
api('api/approve?id='+str(event),'admin',{});ck('批准后愿望板同步已发布',wish()['phase']=='live')
def myticket():return [t for t in api('api/state','s002')['mine'] if t['event_id']==event]
ck('投票不产生票据',not myticket());api('api/join?id='+str(event),'s002',{});ck('主动报名后生成正式票据',myticket()[0]['state']=='booked')
print(json.dumps(dict(environment='本机独立 Tomcat/H2',wish=ident,event=event,model=plan['model'],checks=checks),ensure_ascii=False,indent=2))
