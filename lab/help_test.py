"""Local two-node regression for event help. Uses an isolated synthetic session."""
import concurrent.futures, json, os, sys, uuid
from pathlib import Path
from urllib import error, parse, request

client=request.build_opener(request.ProxyHandler({}))
accounts=json.loads(Path(os.environ['CAMPUS_TEST_CREDENTIALS']).read_text('utf-8-sig'))
tokens={}
checks=[]
def base_for(port):
    keys={18080:'CAMPUS_URL',18081:'CAMPUS_WEB1_URL',18082:'CAMPUS_WEB2_URL'}
    return os.getenv(keys[port],f'http://127.0.0.1:{port}').rstrip('/')
def call(path,user=None,data=None,key=None,port=18080):
    headers={'Authorization':'Bearer '+tokens[user]} if user else {}
    if key: headers['Idempotency-Key']=key
    req=request.Request(base_for(port)+path,headers=headers,data=None if data is None else parse.urlencode(data).encode())
    try:
        with client.open(req,timeout=12) as response: return response.status,json.load(response)
    except error.HTTPError as ex:return ex.code,json.load(ex)
def check(label,truth):
    checks.append({'check':label,'passed':bool(truth)})
    assert truth,label
def uid():return str(uuid.uuid4())
for user in ['s001','s002','club','admin']:
    tokens[user]=call('/api/auth/login',data={'user':user,'password':accounts[user]})[1]['token']
run='QA-'+uuid.uuid4().hex
try:
    event=call('/api/create','club',{'title':run+'-help','place':'南教楼','capacity':3})[1]['id']
    path='/help.jsp?event='+str(event)
    check('未发布场次不可查询',call(path,'s001')[0]==404)
    for op,user in [('submit','club'),('approve','admin')]:
        assert call('/api/'+op+'?id='+str(event),user,{})[0]==200
    def act(user,action,note,rev,key=None,port=18080):
        return call(path+('&requester=s001' if user=='admin' else ''),user,dict(action=action,note=note,category='票据',revision=rev),key or uid(),port)
    check('访客与无处理职责的社团拒绝访问',call(path)[0]==401 and call(path,'club')[0]==403)
    check('首次访问为空',call(path,'s001')[1]['stage']=='new')
    key=uid();check('学生提交后跨节点幂等',act('s001','open','票面显示异常',0,key)[0]==200 and act('s001','open','票面显示异常',0,key,18082)[1]['replayed'])
    check('相同编号不同内容拒绝',act('s001','open','另一个问题',0,key)[0]==409)
    check('其他账号不可读',call(path+'&requester=s001','s002')[0]==403 and not call(path,'s002')[1]['items'])
    check('学生不能添加内部备注',act('s001','internal','内部',1)[0]==403)
    check('校方队列自动关联合成申请人',call(path,'admin')[1]['cases'][0]['requester']=='s001')
    check('校方保存内部备注',act('admin','internal','QA内部核对记录',1)[0]==200)
    check('学生响应剔除内部备注正文',len(call(path,'s001')[1]['items'])==1 and 'QA内部' not in str(call(path,'s001')[1]))
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        codes=list(pool.map(lambda i:act('admin','message','回复'+str(i),2,port=18081+i)[0],range(2)))
    check('并发回复返回成功与冲突',sorted(codes)==[200,409])
    check('解决后学生重新打开',act('admin','resolve','已提供处理方法',3)[0]==200 and act('s001','reopen','仍需帮助',4)[0]==200)
    check('再次解决并关闭',act('admin','resolve','已复核',5)[0]==200 and act('admin','close','归档',6)[0]==200)
    check('关闭后拒绝追加',act('s001','message','追加',7)[0]==409)
finally:
    status,_=call('/api/cleanup','admin',dict(run=run))
    check('临时场次实际删除',status==200 and call(path,'admin')[0]==404)
    Path(sys.argv[1]).write_text(json.dumps(checks,ensure_ascii=False,indent=2),'utf8')
print(len(checks),'checks passed')
