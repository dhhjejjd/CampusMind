"""HTTP acceptance suite. Each run owns its QA-UUID namespace."""
import argparse, base64, concurrent.futures, io, json, math, pathlib, platform, time, urllib.error, urllib.parse, urllib.request, uuid, zipfile
p=argparse.ArgumentParser();p.add_argument("--base",default="http://127.0.0.1:8080");p.add_argument("--report",default="acceptance.json");args=p.parse_args()
run="QA-"+uuid.uuid4().hex; results=[];ctx={}
import os, threading
passwords=json.loads(pathlib.Path(os.environ["CAMPUS_TEST_CREDENTIALS"]).read_text("utf8"))
tokens={}; token_lock=threading.Lock()
def token(user):
    with token_lock:
        if user not in tokens:
            req=urllib.request.Request(args.base+"/api/auth/login",data=urllib.parse.urlencode({"user":user,"password":passwords[user]}).encode())
            with urllib.request.urlopen(req,timeout=10) as response:tokens[user]=json.load(response)["token"]
        return tokens[user]
def api(name,who=None,data=None):
    req=urllib.request.Request(args.base+"/api/"+name,data=None if data is None else urllib.parse.urlencode(data).encode())
    if who:req.add_header("Authorization","Bearer "+token(who))
    with urllib.request.urlopen(req,timeout=9) as r:
        body=r.read()
        return (json.loads(body) if "json" in r.headers.get_content_type() else body),r.headers
def post(op,who,id=1,**data):return api(op+"?id="+str(id),who,data)[0]
def denied(fn,status):
    try:fn()
    except urllib.error.HTTPError as e:
        assert e.code==status,(e.code,status,e.read().decode());return
    raise AssertionError("operation unexpectedly succeeded")
def wait(fn,limit=15):
    end=time.monotonic()+limit;last=None
    while time.monotonic()<end:
        try:
            last=fn()
            if last:return last
        except Exception as e:last=str(e)
        time.sleep(.12)
    raise AssertionError("condition timed out: "+str(last))
def test(name,fn):
    start=time.monotonic()
    try:detail=fn();status="PASS"
    except Exception as e:
        status="FAIL";detail=repr(e)+((": "+e.read().decode()) if isinstance(e,urllib.error.HTTPError) else "")
    results.append(dict(name=name,status=status,detail=detail,ms=round(1000*(time.monotonic()-start),2)));print(status,name,detail or "",flush=True)
def state(who=None):return api("state" if who else "board",who)[0]
def event(id,who="admin"):return next(x for x in state(who)["events"] if x["id"]==id)
def ticket(id,who):return next((x for x in state(who)["mine"] if x["event_id"]==id),{})
anchor=int(time.time())+86400*14
def relocate(eid,place):
    post("venueRequest","club",eid,place=place)
    batch=next(b for b in state("admin")["changes"] if b["event_id"]==eid and b["new_place"]==place and b["status"]=="pending")
    post("venueApprove","admin",eid,batch=batch["id"])
def create(label,offer=0,venue=None):
    venues={"main":"南教楼","timed":"田径场","other":"讲堂群","graph-target":"图书馆总馆"}
    start=anchor+(7200 if label.startswith("graph-") else 14400 if label in ("venue","collision") else 21600 if label in ("比选","占用") else 0)
    return post("create","club",title=run+"-"+label,place=venue or venues.get(label,"体育馆"),starts=start,ends=start+1800,deadline=start,capacity=1,offer_seconds=offer)["id"]
def publish(id):post("submit","club",id);post("approve","admin",id)
def setup():
    wait(lambda:state()["mode"],30)
    board=state()
    ctx["mode"]=board["mode"]
    required={"体育馆","田径场","讲堂群","南教楼","图书馆总馆","图书馆东馆"}
    assert required.issubset({v["name"] for v in board["venues"]}),"missing UTF-8 venue entries at public board"

    ctx["id"]=create("main");ctx["timed"]=create("timed",3);ctx["other"]=create("other")
    for field,place in [("id","南教楼"),("timed","田径场"),("other","讲堂群")]:
        assert event(ctx[field],"club")["place"]==place, "UTF-8 event form did not round-trip"
    return ctx["mode"]
def auth():
    id=ctx["id"];assert all(x["id"]!=id for x in state()["events"])
    denied(lambda:post("submit",None,id),401);denied(lambda:post("submit","club2",id),403)
    denied(lambda:api(f"export?id={id}","club2"),403);denied(lambda:api(f"export?id={id}","s001"),403)
    assert event(id,"club")["phase"]=="draft";post("submit","club",id);post("reject","admin",id);assert event(id,"club")["phase"]=="rejected"
    publish(id);publish(ctx["other"]);publish(ctx["timed"])
def concurrency():
    id=ctx["id"];who=["s001","s002"]*3
    with concurrent.futures.ThreadPoolExecutor(6) as pool:list(pool.map(lambda s:post("join",s,id),who))
    e=event(id);assert(e["booked"],e["waiting"])==(1,1)
    ctx["winner"]=next(s for s in set(who) if ticket(id,s)["state"]=="booked");ctx["waiter"]=next(s for s in set(who) if s!=ctx["winner"])
    denied(lambda:post("join","s999",id),400)
def promote():
    id=ctx["id"];post("cancel",ctx["winner"],id);assert ticket(id,ctx["waiter"])["state"]=="booked"
    post("join",ctx["winner"],id);assert ticket(id,ctx["winner"])["state"]=="waiting"
def timed():
    id=ctx["timed"]
    for who in ("s001","s002","s003"):post("join",who,id)
    post("cancel","s001",id);assert ticket(id,"s002")["state"]=="offered"
    wait(lambda:ticket(id,"s003").get("state")=="offered",12)
    denied(lambda:post("confirm","s002",id),400);post("confirm","s003",id);denied(lambda:post("confirm","s003",id),400)
    assert event(id)["booked"]==1
def conflict():
    id=ctx["id"];loc=event(id)["place"]
    denied(lambda:create("clash",venue=loc),400)
    denied(lambda:post("edit","admin",ctx["other"],place=loc),400)
    post("edit","admin",id,place=loc,capacity=2)
    denied(lambda:post("edit","admin",id,place=loc,capacity=1),400)
    old=int(time.time())-100;post("edit","admin",ctx["other"],place=event(ctx["other"])["place"],deadline=old)
    denied(lambda:post("join","s001",ctx["other"]),400)
def approval_race():
    place="图书馆东馆"
    ids=[create("raceA",venue=place),create("raceB",venue=place)]
    for id in ids:post("submit","club",id)
    def approve(id):
        try:post("approve","admin",id);return 200
        except urllib.error.HTTPError as e:return e.code
    with concurrent.futures.ThreadPoolExecutor(2) as pool:codes=sorted(pool.map(approve,ids))
    assert codes==[200,400],codes
    return codes
def changes():
    id=ctx["id"];who=ctx["waiter"];loc="图书馆总馆"
    relocate(id,loc)
    assert api(f"detail?id={id}","club")[0][0]["place"]==loc
    note=next(x for x in state(who)["notices"] if x["event_id"]==id and loc in x["body"])
    assert (note["seen"],note["is_read"],note["ack"])==(0,0,0)
    for step in ["seen","read","ack"]:post(step,who,id,notice=note["id"])
    n=next(x for x in state(who)["notices"] if x["id"]==note["id"]);assert(n["seen"],n["is_read"],n["ack"])==(1,1,1)
    assert next(x for x in state("club")["summary"] if x["event_id"]==id)["confirmed"]>=1
def checkin():
    id=ctx["id"];who=ctx["waiter"]
    def attend(op,user,event,**data):return api("attendance/"+op,user,dict(id=event,**data))[0]
    t=int(time.time());attend("configure","club",id,register=0,show=t,start=t,stop=event(id)["ends"],revision=0,entrance="主入口",mode="personal")
    if time.time()%30>27:time.sleep(3)
    ticket_code=attend("issue",who,id,entrance="主入口")["code"]
    data=dict(code=ticket_code,entrance="主入口",mode="personal")
    denied(lambda:attend("verify","gate2",id,**data),403)
    denied(lambda:attend("verify","gate",ctx["other"],**data),400)
    assert attend("verify","gate",id,**data)["status"]=="accepted"
    assert attend("verify","gate",id,**data)["status"]=="already"
    assert event(id)["arrived"]==1
    with zipfile.ZipFile(io.BytesIO(api(f"export?id={id}","club")[0])) as z:assert z.testzip() is None and "xl/worksheets/sheet1.xml" in z.namelist()
def middleware():
    id=ctx["id"];relocate(id,"体育馆")
    details,headers=api(f"detail?id={id}","club")
    assert headers["X-Cache"]=="HIT" and details[0]["place"]=="体育馆"
    denied(lambda: api("history"), 401)
    def matches_board():
        expected={e["id"]:(e["title"],e["place"],e["capacity"]) for e in state()["events"]}
        history,h=api("history","s001")
        actual={e["id"]:(e["title"],e["place"],e["capacity"]) for e in history}
        assert h["X-Read-Source"]=="replica" and id not in actual
        return actual==expected
    wait(matches_board)
    return {"first_read_after_write":"HIT","catalog_matches_board":True,"excluded_qa":id,"route":"replica"}
def graph():
    shared=create("graph-shared");target=create("graph-target")
    publish(shared);publish(target)
    post("edit","admin",shared,place=event(shared)["place"],capacity=2)
    for user in ("s001","s002"):post("join",user,shared)
    post("join","s002",target)
    def public_recommendations():
        post("syncGraph","admin")
        catalog={e["id"]:e["title"] for e in state()["events"]}
        rows=api("recommend","s001")[0]
        assert shared not in catalog and target not in catalog
        assert all(r["id"] in catalog and r["title"]==catalog[r["id"]] and r["peers"]>0 for r in rows)
        return [(r["id"],r["peers"]) for r in rows]
    first=public_recommendations()
    assert first==public_recommendations()
    post("cancel","s002",target);public_recommendations()
    post("join","s002",target);public_recommendations()
    post("withdraw","club",target);public_recommendations()
    return dict(shared=shared,target=target,public_results=len(first),qa_excluded=True)
def close():
    post("withdraw","club",ctx["other"]);post("end","club",ctx["id"])
    denied(lambda:post("join","s001",ctx["other"]),400);denied(lambda:api("attendance/issue",ctx["waiter"],dict(id=ctx["id"],entrance="主入口")),400)
def perf():
    total=100;workers=8;lat=[];errors=0
    def read(i):
        stamp=time.perf_counter();state();return (time.perf_counter()-stamp)*1000
    begin=time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        for future in concurrent.futures.as_completed([pool.submit(read,i) for i in range(total)]):
            try:lat.append(future.result())
            except Exception:errors+=1
    duration=time.perf_counter()-begin;lat.sort()
    metrics=dict(platform=platform.platform(),concurrency=workers,requests=total,endpoint="/api/board",public_events=len(state()["events"]),seconds=round(duration,3),error_rate=errors/total,p50_ms=round(lat[math.ceil(len(lat)*.5)-1],2),p95_ms=round(lat[math.ceil(len(lat)*.95)-1],2))
    assert not errors,metrics
    return metrics
for name,fn in [("服务就绪与隔离场次",setup),("鉴权、跨社团、审批",auth),("最后一席、重复报名、RMI资格",concurrency),("取消与重新排队",promote),("限时预留、到期递补、重复确认",timed),("场地冲突、降容和截止",conflict),("同场地并发审批",approval_race),("改场、快照、通知知悉",changes),("跨场票、重复核验、XLSX",checkin)]:test(name,fn)
for name,fn in [("Memcached 与从库公开清单",middleware),("Neo4j 推荐公开边界与重复同步",graph)]:
    if ctx.get("mode")=="本机集成":results.append(dict(name=name,status="SKIP",detail="H2 单机配置未连接外部中间件"))
    else:test(name,fn)
from lab.venue_test import scenario
test("换场助手、MCP 工具与按批次回执",lambda:scenario(args.base,run,create,publish,post,state,denied))
from lab.directory_test import scenario as directory_scenario
test("场馆比选、预览复核、学生待办及回执下钻",lambda:directory_scenario(args.base,run,create,publish,post,state,api,denied))
test("取消与结束",close);test("公共快照负载",perf)
test("清理本次独立场次",lambda:post("cleanup","admin",run=run))
pathlib.Path(args.report).write_text(json.dumps(dict(base=args.base,mode=ctx.get("mode"),run=run,tests=results),ensure_ascii=False,indent=2),"utf8")
raise SystemExit(any(x["status"]=="FAIL" for x in results))

