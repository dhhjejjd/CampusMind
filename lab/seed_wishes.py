from pathlib import Path
import argparse,json,os,random,re,time,uuid
from datetime import datetime,timedelta,timezone
from wish_http import api,tokens,pw
args=argparse.ArgumentParser(description='生成具名教学数据集中的活动愿望与可修改选票。')
args.add_argument('--dataset',required=True);args.add_argument('--profile',choices=['demo','campus','load'],default='demo');args.add_argument('--count',type=int,default=25);args.add_argument('--seed',type=int,default=17);args.add_argument('--close',action='store_true');args.add_argument('--report',required=True,type=Path)
a=args.parse_args()
if not re.fullmatch('[a-z0-9_-]{1,24}',a.dataset):args.error('数据集名称请用小写字母、数字、下划线或短横线。')
count={'demo':3,'campus':12,'load':a.count}[a.profile]
if not 1<=count<=300:args.error('条数须为1至300。')
for u in ['s001','s002','s003']:tokens[u]=api('api/auth/login',fields=dict(user=u,password=pw[u]))['token']
known={r['id']:r for r in api('wishes.jsp','s001')};mk=lambda i:str(uuid.uuid5(uuid.NAMESPACE_URL,'campus-wish-dataset/'+a.dataset+'/'+str(i)))
themes=[('摄影','工作坊'),('图书交流','读书会'),('田径','训练营'),('工程实践','分享会'),('艺术创作','作品展')];rnd=random.Random(a.seed);made=changed=0
anchor=int((datetime.now(timezone(timedelta(hours=8)))+timedelta(days=5)).replace(hour=14,minute=0,second=0,microsecond=0).timestamp())
for i in range(count):
 user=['s001','s002','s003'][i%3];who=['s002','s003','s001'][i%3];id=mk(i);topic,kind=rnd.choice(themes);label=f'〔{a.dataset}〕{topic}同学提案 {i+1:02d}'
 if a.close:
  old=known.get(id)
  if old and not old['closed'] and not old['owner'] and not old['event_id'] and old['title']==label:api('wishes.jsp',user,dict(id=id,action='close'));changed+=1
  continue
 if id not in known:
  start=anchor+i*86400;api('wishes.jsp',user,dict(id=id,action='propose',title=label,kind=kind,minimum_count=4,maximum_count=12,slot_a=start,slot_b=start+4*3600,cutoff=start-86400));made+=1
 old=known.get(id)
 if old and (old['closed'] or old['event_id'] or old['cutoff']<=time.time()):continue
 for slot,choice in [(1,'yes'),(2,'maybe')]:api('wishes.jsp',who,dict(id=id,action='vote',slot_no=slot,answer=choice))
end={r['id']:r for r in api('wishes.jsp','s001')};report=dict(dataset=a.dataset,profile=a.profile,seed=a.seed,target=count,created=made,closed=changed,present=sum(mk(i) in end for i in range(count)),votes=sum(sum(v['total'] for v in end[mk(i)]['votes']) for i in range(count) if mk(i) in end))
a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print(json.dumps(report))
