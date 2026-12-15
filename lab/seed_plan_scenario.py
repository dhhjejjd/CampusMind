from wish_http import *
for u in ('club','admin','s003'):tokens[u]=api('api/auth/login',fields=dict(user=u,password=pw[u]))['token']
import datetime as dt
tz=dt.timezone(dt.timedelta(hours=8));day=dt.datetime.now(tz).replace(hour=14,minute=0,second=0,microsecond=0)+dt.timedelta(days=19);start=int(day.timestamp());ids=[]
for i,(title,place,offset) in enumerate([('编程工作坊：传感器入门','南教楼',0),('替代场次：数据阅读分享','图书馆东馆',7200),('摄影岗位：作品整理','讲堂群',0)]):
 title='个人计划验证 · '+title
 matches=[e for e in api('api/state','club')['events'] if e['title']==title]
 if matches:ids.append(matches[0]['id']);continue
 n=start+offset
 id=api('api/create','club',dict(title=title,place=place,capacity=10,starts=n,ends=n+3600,deadline=n))['id'];api('api/submit?id='+str(id),'club',{});api('api/approve?id='+str(id),'admin',{});ids.append(id)
sh=next((s for s in api('shifts.jsp','s003') if s['event_id']==ids[2]),None)
if not sh:
 id=str(uuid.uuid4());path='shifts.jsp?event='+str(ids[2]);api(path,'club',dict(action='invite',id=id,student='s003',duty='作品整理岗',starts=start,ends=start+3600));api(path,'s003',dict(action='accept',id=id,revision=1))
print(json.dumps(dict(ids=ids,date=day.date().isoformat(),starts=start)))
