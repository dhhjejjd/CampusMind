"""Batch 1 integration tests. Credentials are supplied by the operator and never written."""
from pathlib import Path
import concurrent.futures,datetime as dt,json,os,sys,uuid,urllib.parse,urllib.request,urllib.error
op=urllib.request.build_opener(urllib.request.ProxyHandler({}));tokens={};checks=[]
def base_for(port):
    keys={18080:'CAMPUS_URL',18081:'CAMPUS_WEB1_URL',18082:'CAMPUS_WEB2_URL'}
    return os.getenv(keys[port],f'http://127.0.0.1:{port}').rstrip('/')
def call(path,user='',body=None,key=None,port=18080):
    headers={'Authorization':'Bearer '+tokens[user]} if user else {}
    if key:headers['Idempotency-Key']=key
    if isinstance(body,dict):
        if path.startswith('/api/'): body=urllib.parse.urlencode(body).encode()
        else:headers['Content-Type']='application/json';body=json.dumps(body).encode()
    r=urllib.request.Request(base_for(port)+path,data=body,headers=headers)
    try:
        with op.open(r,timeout=15) as response:return response.status,json.load(response)
    except urllib.error.HTTPError as e:return e.code,{'error':e.read(500).decode(errors='replace')}
def check(name,ok):
    checks.append(dict(test=name,passed=bool(ok)));assert ok,name
pw=json.loads(Path(os.environ['CAMPUS_TEST_CREDENTIALS']).read_text('utf-8-sig'))
for user in ['club','club2','admin','s001']:tokens[user]=call('/api/auth/login',body={'user':user,'password':pw[user]})[1]['token']
run='QA-'+uuid.uuid4().hex
try:
    status,created=call('/api/create','club',dict(title=run+'-筹备',place="南教楼",capacity=24))
    assert 'id' in created,(status,created)
    eid=created['id']
    url=f'/preparation.jsp?id={eid}';draft=dict(goal='活动试讲',people=24,agenda='导入与讨论',materials='待查投影',tasks=[dict(name='核对设备',owner='物资岗',due='',priority='常规',done=False)])
    check('草稿初始为空',call(url,'club')[1]['revision']==0)
    check('访客、学生及其他社团不能读', [call(url,u)[0] for u in ['', 's001','club2']]==[401,403,403])
    check('校方可读但不能写',call(url,'admin')[0]==200 and call(url+'&revision=0','admin',draft,str(uuid.uuid4()))[0]==403)
    key=str(uuid.uuid4())
    check('第一版提交',call(url+'&revision=0','club',draft,key)[1]['revision']==1)
    check('另一节点重放不新增版本',call(url+'&revision=0','club',draft,key,18082)[1]['replayed'])
    check('重放时改变内容被拒绝',call(url+'&revision=0','club',dict(draft,people=25),key)[0]==409)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        results=list(pool.map(lambda i:call(url+'&revision=1','club',dict(draft,people=25+i),str(uuid.uuid4()),18081+i)[0],range(2)))
    check('双节点同时保存仅一个成功',sorted(results)==[200,409])
    check('历史两版可对照',len(call(url,'club')[1]['versions'])==2)
    check('无效人数被拒绝',call(url+'&revision=2','club',dict(draft,people=0),str(uuid.uuid4()))[0]==400)
    board=call('/api/board')[1];domain={v['name'] for v in board['venues']}
    for metric,period in [('waiting','week'),('arrived','nextWeek'),('booked','today')]:
        s,data=call('/board-metrics.jsp?'+urllib.parse.urlencode(dict(metric=metric,period=period)))
        def localdate(t):return dt.datetime.fromtimestamp(t,dt.timezone(dt.timedelta(hours=8))).date().isoformat()
        candidates=[e for e in board['events'] if e['place'] in domain and data['from']<=localdate(e['starts'])<data['until']]
        ordered=sorted(candidates,key=lambda e:(-e[metric],e['starts'],e['id']))[:5]
        check(period+' / '+metric+' 独立快照对账',s==200 and [(e['id'],e[metric]) for e in ordered]==[(e['id'],e[metric]) for e in data['rows']])
    check('空集合与非法指标',call('/board-metrics.jsp?place=unknown')[1]['rows']==[] and call('/board-metrics.jsp?metric=invalid')[0]==400)
finally:
    call('/api/cleanup','admin',dict(run=run));Path(sys.argv[1]).write_text(json.dumps(checks,ensure_ascii=False,indent=2),'utf8')
print(len(checks),'checks')

