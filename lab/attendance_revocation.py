"""Additional checks on disposable local seed event 4, after the browser suite."""
import sys,json,time,pathlib,urllib.request as http,urllib.parse,urllib.error
root=pathlib.Path(sys.argv[1]);pw=json.loads((root/'private-accounts.json').read_text());ports=list(map(int,sys.argv[2:4]));tokens={}
def send(node,user,path,data=None,grant=''):
    h={'Authorization':'Bearer '+tokens[user],'X-Campus-Grant':grant} if user else {}
    r=http.Request('http://127.0.0.1:%d/api/%s'%(ports[node],path),headers=h,data=None if data is None else urllib.parse.urlencode(data).encode())
    try:res=http.urlopen(r)
    except urllib.error.HTTPError as e:res=e
    with res:return res.status,json.load(res)
def login(user):tokens[user]=send(0,'','auth/login',dict(user=user,password=pw[user]))[1]['token']
def run(n,u,op,grant='',**d):return send(n,u,'attendance/'+op,dict(id=4,**d),grant)
def check(msg,value):
    assert value,msg
    print('PASS',msg,flush=True)
def cfg(mode,stop):
    t=int(time.time())
    return run(0,'club','configure',entrance='North',revision=run(0,'club','status')[1]['revision'],mode=mode,register=0,show=t,start=t,stop=stop)
if __name__=='__main__':
    for u in ['gate','club','s002','s003','operations']:login(u)
    t=int(time.time());cfg('public',t+160)
    check('temporary gate grant created',send(0,'operations','auth/grant',dict(user='s003',role='gate',scope='4',expires=t+120))[0]==200)
    login('s003');gid=send(0,'s003','auth/me')[1]['grants'][0]['gid']
    code=run(0,'s003','issue',gid,entrance='North')[1]['code']
    check('temporary gate revoked',send(0,'operations','auth/revoke',dict(user='s003',grant=gid))[0]==200)
    check('other node rejects public code after gate revocation','撤销' in run(1,'s002','verify',entrance='North',mode='public',code=code)[1]['error'])
    cfg('personal',int(time.time())+3);code=run(0,'s002','issue',entrance='North')[1]['code'];time.sleep(3.1)
    check('other node enforces exclusive cutoff','关闭' in run(1,'gate','verify',entrance='North',mode='personal',code=code)[1]['error'])
    cfg('personal',int(time.time())+80);code=run(0,'s002','issue',entrance='North')[1]['code']
    check('ticket cancelled',send(0,'s002','cancel?id=4',{})[0]==200)
    check('other node rejects withdrawn ticket', '有效票' in run(1,'gate','verify',entrance='North',mode='personal',code=code)[1]['error'])
    check('rebook after withdrawal',send(0,'s002','join?id=4',{})[0]==200)
    check('old code cannot follow replacement ticket',run(1,'gate','verify',entrance='North',mode='personal',code=code)[0]==400)
    code=run(0,'s002','issue',entrance='North')[1]['code']
    check('organizer cancels event',send(0,'club','withdraw?id=4',{})[0]==200)
    check('other node rejects unexpired code after cancellation','关闭' in run(1,'gate','verify',entrance='North',mode='personal',code=code)[1]['error'])
    for f in root.glob('tomcat-*/logs/**/*'):
        if f.is_file():assert code.encode() not in f.read_bytes(),f.name
    print('PASS sampled primary Tomcat log files contain no complete sampled credential')
