from wish_http import *
for u in ('club','admin','s001','s002','s003'):tokens[u]=api('api/auth/login',fields=dict(user=u,password=pw[u]))['token']
ev=int(os.environ['CAMPUS_ROOM_EVENT']);event=next(e for e in api('api/state','club')['events'] if e['id']==ev);id=str(uuid.uuid4());path='shifts.jsp?event='+str(ev)
api(path,'club',dict(action='invite',id=id,student='s003',duty='作品说明台',starts=event['starts'],ends=event['ends']))
api(path,'s002',dict(action='accept',id=id,revision=1),403);api(path,'s003',dict(action='accept',id=id,revision=1))
ck('本人主动确认后进入有效排班',any(s['id']==id and s['stage']=='accepted' for s in api('shifts.jsp','s003')))
ck('学生读取仅返回本人岗位',not any(s['id']==id for s in api('shifts.jsp','s001')))
print(json.dumps(dict(event=ev,checks=checks),ensure_ascii=False,indent=2))
