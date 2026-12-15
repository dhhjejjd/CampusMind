from wish_http import *
for u in ('club','s001','s002','s003','admin'):tokens[u]=api('api/auth/login',fields=dict(user=u,password=pw[u]))['token']
event=int(os.environ['CAMPUS_ROOM_EVENT']);ev=next(e for e in api('api/state','club')['events'] if e['id']==event);baseT=int(ev['starts']);path='forum.jsp?event='+str(event)
def action(user,op,expect=200,**fields):return api(path,user,dict(action=op,**fields),expect)
action('club','open',topic='摄影工作坊分享交流',requirements='题目、方法和作品说明',deadline=int(time.time())+7200)
ids=[]
for i,(author,title) in enumerate([('s001','构图与景别'),('s003','自然光人像')]):
 id=str(uuid.uuid4());ids.append(id);fields=dict(id=id,title=title,abstract='介绍一次拍摄练习中的选题与作品。')
 action(author,'draft',revision=0,**fields);action(author,'submit',revision=1,**fields)
 action('club','assign',400,id=id,revision=2,reviewer=author);action('club','assign',id=id,revision=2,reviewer='s002')
 rev=3
 if i==0:
  action('s002','recuse',id=id,revision=rev);action('club','assign',id=id,revision=rev+1,reviewer='s003');rev+=2
 reviewer='s003' if i==0 else 's002';rv=next(x for x in api(path,reviewer)['reviews'] if x['id']==id);assert 'author' not in rv
 action(reviewer,'review',id=id,revision=rev,internal='内部核对完成',feedback='建议补充作品示例');rev+=1
 own=next(p for p in api(path,author)['mine'] if p['id']==id);assert 'internal_note' not in own and own['feedback']
 action('club','accept',id=id,revision=rev);rev+=1
 action('club','schedule',id=id,revision=rev,place='讲堂群',starts=baseT+300,ends=baseT+900,buffer=1)
ck('作者回避、人工评审与对作者反馈分离',True)
action('club','release',400,version=0);ck('冲突排期拒绝发布，公开版本仍为空',not api(path,'s001')['published'])
def schedule(paper,start):
 row=next(r for r in api(path,'club')['managed'] if r['id']==paper)
 action('club','schedule',id=paper,revision=row['revision'],place='讲堂群',starts=baseT+start,ends=baseT+start+450,buffer=1)
schedule(ids[1],1500);action('club','release',version=0)
def notices(u):return [n for n in api('api/state',u)['notices'] if n['event_id']==event and '论坛议题' in n['body']]
before=[len(notices(u)) for u in ('s001','s003')];schedule(ids[1],2200);action('club','release',version=1)
after=[len(notices(u)) for u in ('s001','s003')];versions=api(path,'s001')['published']
ck('保留两版公开排期，仅改期讲者收到新增通知',len(versions)==2 and after==[before[0],before[1]+1]);ck('未公开排期与内部评审记录不进入公开快照',all('author' not in x and 'internal_note' not in x for x in json.loads(versions[0]['payload'])))
print(json.dumps(dict(event=event,version=versions[0]['version_no'],notificationsBefore=before,notificationsAfter=after,checks=checks),ensure_ascii=False,indent=2))
