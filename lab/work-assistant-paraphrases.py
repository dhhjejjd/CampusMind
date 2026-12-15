"""Extra free-form model routing probes on the isolated acceptance fixture."""
import os,json,pathlib,requests
out=pathlib.Path(os.environ['CAMPUS_EVIDENCE_DIR'])
pw=json.loads(pathlib.Path(os.environ['CAMPUS_TEST_CREDENTIALS']).read_text('utf8'))
a=os.environ['CAMPUS_URL'];b=os.environ['CAMPUS_PEER_URL']
examples={
 'club':[('草案箱里还存着什么','draft'),('我有哪些活动还没递交申请','draft'),('大家排队等名额的是哪几场','waiting'),('已经对外开放的活动有哪些','live')],
 'admin':[('哪些申请还在等我点头','pending'),('有没有已经送上来但还没审完的活动','pending'),('找出排队等席位的活动','waiting'),('已经开始对外招人的活动有哪些','live')],
 'gate2':[('我今天负责给哪些活动验票','live'),('哪些活动归我在入口值守','live'),('每场已经进去了多少人','arrived'),('帮我看一眼入场计数','arrived')]}
results=[]
for role,items in examples.items():
 token=requests.post(a+'/api/auth/login',data={'user':role,'password':pw[role]},timeout=15).json()['token']
 for q,wanted in items:
  r=requests.post([a,b][len(results)%2]+'/work-assistant.jsp',headers={'Authorization':'Bearer '+token},data={'q':q},timeout=90);r.raise_for_status();x=r.json()
  results.append(dict(role=role,q=q,expected=wanted,actual=x.get('tool','unsupported'),source=x['source'],passed=x.get('tool')==wanted))
(out/'口语模型路由.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),'utf8')
print(sum(r['passed'] for r in results),'/',len(results));print([(r['q'],r['actual']) for r in results if not r['passed']])
