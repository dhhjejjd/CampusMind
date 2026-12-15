from wish_http import *
for u in ('s001','s002','admin'):tokens[u]=api('api/auth/login',fields=dict(user=u,password=pw[u]))['token']
ids=[];now=int(time.time());tag=uuid.uuid4().hex[:5]
for user,title in [('s001','校园摄影入门：构图实践'),('s002','校园摄影入门：构图工作坊')]:
 i=str(uuid.uuid4());ids.append(i);api('wishes.jsp',user,dict(action='propose',id=i,title=title+' '+tag,kind='工作坊',minimum_count=5,maximum_count=10,slot_a=now+864000,slot_b=now+950400,cutoff=now+432000))
v=api('wish-links.jsp','admin',dict(action='suggest',source=ids[0]));m=next(m for m in v['items'] if m['id']==ids[1])
ck('真实模型提出相似候选及理由',v['model']=='qwen2.5:7b' and bool(m['reason']))
args=dict(action='merge',source=ids[0],target=ids[1],reason=m['reason']);api('wish-links.jsp','s001',args,403);api('wish-links.jsp','admin',args)
w={r['id']:r for r in api('wishes.jsp','s001')};ck('管理员确认后两条原文仍存在',w[ids[0]]['closed']==1 and w[ids[1]]['closed']==0)
ck('原始关联理由可追溯',any(l['source_id']==ids[0] and l['target_id']==ids[1] for l in api('wish-links.jsp','s001')))
print(json.dumps(dict(checks=checks,reason=m['reason']),ensure_ascii=False,indent=2))
