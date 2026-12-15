from wish_http import *
for u in ['club','s002']:tokens[u]=api('api/auth/login',fields=dict(user=u,password=pw[u]))['token']
event=int(os.environ['CAMPUS_ROOM_EVENT']);path='event-review.jsp?event='+str(event)
api(path,'s002',expect=403);v=api(path,'club')
ck('答复与真实签到的分母可核对',v['answered']==1 and v['publicQuestions']==1 and v['checked']==1 and v['confirmed']==1)
api(path,'club',dict(revision=v['revision'],proposal='下场工作坊在议程中说明组照要求',outcome='下一场结束后复核同类问题'))
new=api(path,'club');ck('负责人、版本和待核验观察已保存',new['revision']==v['revision']+1 and new['history'][0]['owner']=='club')
print(json.dumps(dict(event=event,checked=v['checked'],confirmed=v['confirmed'],answered=v['answered'],publicQuestions=v['publicQuestions'],checks=checks),ensure_ascii=False,indent=2))
