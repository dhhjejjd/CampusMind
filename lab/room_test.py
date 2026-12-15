from wish_http import *
for user in ('gate','s002','s001','club','admin'):tokens[user]=api('api/auth/login',fields=dict(user=user,password=pw[user]))['token']
eid=int(os.environ['CAMPUS_ROOM_EVENT'])
def post(user,op,expect=200,**fields):return api('room.jsp',user,dict(event=eid,action=op,**fields),expect)
def view(user=''):return api('room.jsp?event='+str(eid)+('&projection=1' if not user else ''),user)
ticket=next(t for t in api('api/state','s002')['mine'] if t['event_id']==eid)
post('s001','ask',403,body='未签到');ck('未签到不能提问',True)
if ticket['state']!='in':
    rule=api('api/attendance/status','club',dict(id=eid));n=rule['serverTime']
    api('api/attendance/configure','club',dict(id=eid,revision=rule['revision'],mode='personal',entrance='主入口',register=0,show=n,start=n,stop=n+90))
    code=api('api/attendance/issue','s002',dict(id=eid,entrance='主入口'))['code']
    api('api/attendance/verify','gate',dict(id=eid,entrance='主入口',mode='personal',code=code))
question='作品讲评环节可以展示组照吗？';post('s002','ask',body=question)
row=next(q for q in view('club')['questions'] if q['question']==question);qid=row['id']
ck('待审问题对公开投影不可见',all(q['id']!=qid for q in view()['questions']))
post('s002','publish',403,question=qid);post('club','publish',question=qid)
for _ in range(2):post('s002','upvote',question=qid)
ck('主持审核后公开；重复赞同去重',next(q for q in view()['questions'] if q['id']==qid)['votes']==1)
post('club','poll',prompt='下一次工作坊希望侧重什么？',a='构图',b='光线')
for v in (1,2,2):post('s002','ballot',choice=v)
p=view()['poll'][0];ck('改票后只有一张有效票',p['a_count']==0 and p['b_count']==1)
post('club','endpoll');post('s002','ballot',400,choice=1)
post('club','answer',question=qid,body='可以，请准备三张主题相关的照片。')
q=next(q for q in view()['questions'] if q['id']==qid)
ck('公开答复与主持人原文一致，响应无作者字段',q['response_text']=='可以，请准备三张主题相关的照片。' and 'author' not in q)
print(json.dumps(dict(event=eid,checks=checks),ensure_ascii=False,indent=2))
