"""End-to-end identity, consent and multi-instance checks; no credentials in the report."""
import json,os,pathlib,re,subprocess,secrets,sys,time,urllib.request,urllib.error,urllib.parse,uuid,zipfile,io
pw=json.loads(pathlib.Path(os.environ["CAMPUS_TEST_CREDENTIALS"]).read_text("utf8"))
run="QA-"+uuid.uuid4().hex;uid="qa"+uuid.uuid4().hex[:18];marker="private-"+uuid.uuid4().hex
results=[]
endpoints={18080:os.environ.get("CAMPUS_URL","http://127.0.0.1:18080"),18081:os.environ.get("CAMPUS_WEB1_URL","http://127.0.0.1:18081"),18082:os.environ.get("CAMPUS_WEB2_URL","http://127.0.0.1:18082")}
def req(op,form=None,t="",grant="",port=18080,status=200):
    headers={"Authorization":"Bearer "+t} if t else {}
    if grant:headers["X-Campus-Grant"]=grant
    r=urllib.request.Request(endpoints[port].rstrip("/")+"/api/"+op,data=None if form is None else urllib.parse.urlencode(form).encode(),headers=headers)
    try:
        with urllib.request.urlopen(r,timeout=18) as response:
            assert response.status==status,(op,status,response.status)
            raw=response.read()
            return json.loads(raw) if 'json' in response.headers.get_content_type() else raw
    except urllib.error.HTTPError as e:
        assert e.code==status,(op,e.code,status,e.read().decode());return {}
def login(u,p=None,port=18080):return req("auth/login",dict(user=u,password=p or pw[u]),port=port)["token"]
def check(label,condition):assert condition,label;results.append(dict(check=label,status="本地验证通过"))
def denied(op,form=None,t="",grant="",port=18080):return req(op,form,t,grant,port,403 if t else 401)
admin=login("admin");system=login("operations");club=login("club")
password=secrets.token_urlsafe(25)
try:
    recovery=req("auth/register",dict(user=uid,password=password,role="system"))["recovery"]
    old=login(uid,password,18081)
    check("自助注册为学生；跨实例共享会话",req("auth/me",t=old,port=18082)["role"]=="student")
    denied("auth/users",t=old);denied("auth/grant",dict(user=uid,role="system"),old)
    req("auth/profile",dict(display=marker,personalized=0),old)
    check("推荐关闭及个人字段隔离",req("recommend",t=old)==[] and marker not in json.dumps(req("board")))
    eid=req("create",dict(title=run+"-test",place="南教楼",capacity=1),club)["id"]
    req(f"submit?id={eid}",{},club);req(f"approve?id={eid}",{},admin);req(f"join?id={eid}",{},old)
    status=req("attendance/status",dict(id=eid),club);n=status["serverTime"]
    req("attendance/configure",dict(id=eid,revision=0,register=0,show=n,start=n,stop=n+300,entrance="主入口",mode="personal"),club)
    if time.time()%30>24:time.sleep(6)
    ticket=req("attendance/issue",dict(id=eid,entrance="主入口"),old)["code"]
    form=dict(id=eid,entrance="主入口",mode="personal",code=ticket)
    denied(f"export?id={eid}",t=old);denied("attendance/verify",form,old)
    scope=dict(user=uid,role="gate",scope=eid,expires=int(time.time())+120)
    req("auth/grant",scope,system);denied("auth/me",t=old,port=18082)
    old=login(uid,password);gid=req("auth/me",t=old)["grants"][0]["gid"]
    check("限场授权；签到工作台仅当前场次", [e["id"] for e in req("state",t=old,grant=gid)["events"]]==[eid])
    denied("attendance/verify",{**form,"id":1},old,gid)
    req("attendance/verify",form,old,gid,18082)
    assert req("attendance/verify",form,old,gid)["status"]=="already"
    board=req("board");check("核验一次且保留发生地点",next(e["arrived"] for e in board["events"] if e["id"]==eid)==1 and any(e["venue_name"]==run and e["n"]==1 for e in board["entries"]))
    req("auth/revoke",{"user":uid,"grant":gid},system);denied("auth/me",t=old,grant=gid,port=18081)
    check("跨实例撤权旧会话拒绝",True)
    req("auth/grant",{**scope,"expires":int(time.time())+4},system)
    old=login(uid,password);grant=req("auth/me",t=old)["grants"][0]
    while time.time()<grant["expires"]+.1:time.sleep(.1)
    denied("auth/me",t=old,grant=grant["gid"]);check("到期授权服务端拒绝",True)
    req("auth/freeze",dict(user=uid),system);denied("auth/me",t=old,port=18082);req("auth/login",dict(user=uid,password=password),status=401)
    req("auth/unfreeze",dict(user=uid),system);old=login(uid,password);req("auth/logoutAll",{},old);denied("auth/me",t=old)
    new=secrets.token_urlsafe(24);old=login(uid,password);req("auth/password",{"current":password,"password":new},old);denied("auth/me",t=old)
    reset=secrets.token_urlsafe(24);req("auth/recover",dict(user=uid,recovery=recovery,password=reset))
    req("auth/recover",dict(user=uid,recovery=recovery,password=new),status=401)
    check("冻结、解冻、改密、恢复码单次使用及退出全部设备",True)
    old=login(uid,reset);raw=req(f"export?id={eid}",t=club)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:xml=b"".join(z.read(n) for n in z.namelist() if n.endswith('.xml'))
    check("名单字段最小化",uid.encode() in xml and all(v.encode() not in xml for v in (ticket,marker,password,reset)))
    a=login("reviewer");records=req("auth/audit?action=/attendance/verify",t=a)
    check("只读审计员可追溯签到拒绝",any(l["result"]=="denied" and l["actor"]==uid and l["request_id"] and l["node"] for l in records))
    denied("auth/grant",scope,a)
    snapshot=json.dumps(req("board"));audit=json.dumps(req("auth/audit",t=a))
    check("公开聚合与审计无敏感标记",all(x not in snapshot for x in (ticket,uid,marker)) and all(x not in audit for x in (ticket,marker,password,recovery,reset,old)))
    with zipfile.ZipFile(io.BytesIO(req(f"export?id={eid}&purpose=review",t=club))) as z:
        summary=b"".join(z.read(n) for n in z.namelist() if n.endswith(".xml"))
        check("复盘用途导出仅状态及人数",uid.encode() not in summary and "人数".encode() in summary)
    denied(f"export?id={eid}&purpose=school-review",t=club)
    req(f"export?id={eid}&purpose=school-review",t=admin)
    records=req("auth/audit?action=/export",t=a)
    check("校方专属用途与审计",any(row["result"]=="ok" and "school-review" in row["summary"] and row["resource_id"]==str(eid) for row in records))
    req("auth/close",{"current":reset},old);denied("auth/me",t=old)
    with zipfile.ZipFile(io.BytesIO(req(f"export?id={eid}",t=club))) as z:
        after=b"".join(z.read(n) for n in z.namelist() if n.endswith(".xml"))
        check("注销撤销会话、已签到票去标识化",uid.encode() not in after and b"anon-" in after)
    logs=[pathlib.Path(path).read_bytes() for path in os.environ.get("CAMPUS_TEST_LOGS","").split(os.pathsep) if path]
    for name in filter(None,os.environ.get("CAMPUS_TEST_CONTAINERS","").split(",")):
        assert re.fullmatch(r"[a-zA-Z0-9_.-]+",name)
        logs.append(subprocess.check_output(["docker","logs","--since","5m",name],stderr=subprocess.STDOUT,timeout=12))
    if logs:
        assert all(b"trace=" in data for data in logs),"missing application request traces"
        for data in logs:
            for x in (marker,password,reset,old,ticket,recovery):assert x.encode() not in data,"sensitive marker in application log"
        check("实测应用日志无合成私密标记",True)
finally:
    req("cleanup",dict(run=run),admin)
    pathlib.Path(sys.argv[1]).write_text(json.dumps(results,ensure_ascii=False,indent=2),"utf8")
print(len(results),"checks")
