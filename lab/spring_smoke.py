"""Acceptance checks against a dedicated portable fixture. Uses temporary accounts/events."""
import argparse
import concurrent.futures
import io
import json
import pathlib
import uuid
import zipfile
import requests

def mobile_routes(node, student):
    """Probe the routes used by the APK without sending prompts or changing bookings."""
    reads = {
        "student-chat?view=today&paused=1": "picks",
        "todo": "tasks",
        "study-help": "items",
        "peer-study": "slots",
        "personal-plan": "revision",
    }
    for suffix, key in reads.items():
        url = node + "/api/" + suffix
        assert requests.get(url, timeout=10).status_code == 401, suffix
        response = requests.get(url, headers=student, timeout=10)
        assert response.status_code == 200 and key in response.json(), (suffix, response.status_code)
        assert "no-store" in response.headers.get("Cache-Control", ""), suffix
    lab = node + "/api/study-lab"
    exercise = {"action": "read", "topic": "boundary"}
    assert requests.post(lab, data=exercise, timeout=10).status_code == 401
    result = requests.post(lab, data=exercise, headers=student, timeout=10)
    assert result.status_code == 200 and result.json()["topic"] == "boundary", result.status_code
    demand = node + "/api/demand"
    hidden = {"action": "read", "rid": str(uuid.uuid4())}
    assert requests.post(demand, data=hidden, timeout=10).status_code == 401
    assert requests.post(demand, data=hidden, headers=student, timeout=10).status_code == 403
    assert requests.get(demand, headers=student, timeout=10).status_code == 405
    print("PASS mobile REST: five private reads, practice, hidden demand and wrong method", flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",required=True)
    parser.add_argument("--second")
    parser.add_argument("--accounts",required=True,type=pathlib.Path)
    args=parser.parse_args()
    accounts=json.loads(args.accounts.read_text("utf8"))
    def login(uid):
        r=requests.post(args.url+"/api/auth/login",data={"user":uid,"password":accounts[uid]},timeout=15)
        r.raise_for_status()
        token=r.json()["token"]
        assert len(token.split("."))==3
        return {"Authorization":"Bearer "+token}
    def check(label,ok):
        if not ok:raise AssertionError(label)
        print("PASS",label,flush=True)
    node=args.second or args.url
    for uid,role in {"s001":"student","club":"club","gate":"gate","admin":"admin","operations":"system","reviewer":"auditor"}.items():
        identity=login(uid)
        me=requests.get(node+"/api/auth/me",headers=identity).json()
        check("role "+uid,me["role"]==role and me["user"]==uid)
        audit=requests.get(node+"/api/auth/audit",headers=identity)
        check("audit permission "+uid,audit.status_code==(200 if role in {"system","auditor"} else 403))
    check("public screen anonymous policy",requests.get(node+"/api/board").ok and requests.get(node+"/api/auth/users").status_code==401)
    student=login("s001")
    check("second endpoint recognizes signed session",requests.get(node+"/api/auth/me",headers=student).json()["user"]=="s001")
    mobile_routes(node, student)
    check("anonymous history rejected", requests.get(node+"/api/history").status_code == 401)
    history=requests.get(node+"/api/history",headers=student)
    check("history retains array and read-source",history.ok and isinstance(history.json(),list) and history.headers["X-Read-Source"] in {"replica","local-h2"})
    check("anonymous private knowledge rejected",requests.get(node+"/api/knowledge/demo/"+str(uuid.uuid4())).status_code==401)
    check("anonymous face management rejected",requests.get(node+"/api/face/manage").status_code==401)
    event="/api/v2/events/3"
    host=login("admin")
    def work(base,q,prior=None):
        prior=prior or {}
        resp=requests.post(base+"/compat/work-assistant",headers=host,data={"q":q,"previous":prior.get("tool",""),"day":prior.get("day",""),"place":prior.get("place","")},timeout=85)
        resp.raise_for_status()
        return resp.json()
    import os
    if os.environ.get("CAMPUS_REAL_MODEL_TEST")=="1":
        inferred=work(node,"找出排队等席位的活动")
        print("Model routing:",inferred.get("source"),inferred.get("tool"))
        check("local model maps paraphrase to waitlist",inferred.get("source")=="qwen2.5-1.5b" and inferred.get("tool")=="waiting")
    first=work(args.url,"今天体育馆已发布场次")
    changed=work(node,"换到图书馆东馆",first)
    check("venue follow-up keeps date and role queue",changed["place"]=="图书馆东馆" and changed["day"]=="今天" and changed["tool"]=="live")
    tomorrow=work(args.url,"那明天呢",changed)
    check("date follow-up keeps changed venue",tomorrow["day"]=="明天" and tomorrow["place"]=="图书馆东馆")
    undated=work(node,"不限日期",tomorrow)
    check("clear day keeps venue",not undated["day"] and undated["place"]=="图书馆东馆" and all(e["place"]=="图书馆东馆" for e in undated["rows"]))
    check("clear venue retains live queue",work(args.url,"不限场馆",undated)["place"]=="")
    second=login("s002")
    team=requests.post(node+event+"/teams",headers=student,json={"name":"接口验收","capacity":2})
    team.raise_for_status()
    url=event+"/teams/"+team.json()["data"]
    check("single-person team cannot finalize",requests.post(node+url+"/finalize",headers=student).status_code==409)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        result=list(pool.map(lambda endpoint:requests.post(endpoint+url+"/join",headers=second),[args.url,node]))
    check("duplicate join returns same two members",all(x.ok and x.json()["data"]==2 for x in result))
    check("team of two finalizes",requests.post(node+url+"/finalize",headers=student).ok)
    live=requests.post(node+event+"/polls",headers=host,json={"kind":"multi","choices":["A","B"],"prompt":"现场限定"}).json()["data"]
    check("advance live answer refused",requests.put(args.url+event+"/polls/"+live+"/answer",headers=student,json={"values":["A"]}).status_code==409)
    paused=requests.post(node+event+"/polls",headers=host,json={"kind":"multi","window":"survey","choices":["A","B"],"prompt":"停止收集"}).json()["data"]
    pause_path=event+"/polls/"+paused
    check("host can close survey",requests.post(node+pause_path+"/close",headers=host).ok)
    check("stale page cannot answer closed survey",requests.put(args.url+pause_path+"/answer",headers=student,json={"values":["A"]}).status_code==409)
    polls={}
    for kind,choices,answer in [("rank",["甲","乙"],["乙","甲"]),("multi",["甲","乙"],["甲","乙"]),("open",[],["活动反馈"])]:
        poll=requests.post(node+event+"/polls",headers=host,json={"window":"survey","kind":kind,"choices":choices,"prompt":kind})
        poll.raise_for_status();path=node+event+"/polls/"+poll.json()["data"]
        polls[kind]=poll.json()["data"]
        check(kind+" submission",requests.put(path+"/answer",headers=student,json={"values":answer}).ok)
        check(kind+" moderation permissions",requests.post(path+"/pin",headers=student).status_code==403 and requests.post(path+"/pin",headers=host).ok)
    other=requests.post(node+event+"/polls",headers=host,json={"window":"survey","kind":"open","choices":[],"prompt":"second"}).json()["data"]
    check("peer cannot read free text", "活动反馈" not in requests.get(args.url+event,headers=second).text)
    check("second response from same person",requests.put(node+event+"/polls/"+other+"/answer",headers=student,json={"values":["归并前回答"]}).ok)
    check("merge preserves source responses",requests.post(node+event+"/polls/"+polls["open"]+"/merge",headers=host,params={"target":other}).ok and
          any(p["id"]==other and p["responses"] for p in requests.get(node+event,headers=host).json()["data"]["polls"]))
    places=[v["name"] for v in requests.get(node+"/api/board").json()["venues"]][:2]
    import time
    now=int(time.time())+3600*24*100
    owner=login("club")
    catalog=requests.get(node+"/api/board").json()["venues"]
    assets=node+"/assets/"
    buildings=requests.get(assets+"campus-landmarks.json").json()["buildings"]
    pins={p["id"]:p for p in requests.get(assets+"campus-config.json").json()["venues"]}
    combined=next(p for p in requests.get(args.url+event,headers=host).json()["data"]["polls"] if p["id"]==other)
    check("one participant after merging two responses",combined["participants"]==1 and combined["submissions"]==2 and len(combined["responses"])==1)
    check("captain must first disband",requests.post(node+"/api/cancel",headers=student,data={"id":3}).status_code==400)
    check("member may cancel",requests.post(node+"/api/cancel",headers=second,data={"id":3}).ok)
    remaining=requests.get(args.url+event,headers=student).json()["data"]["teams"][0]
    check("refund reopens team with one participant",remaining["members"]==1 and remaining["stage"]=="forming")
    check("cannot finalize with former participant",requests.post(args.url+url+"/finalize",headers=student).status_code==409)
    check("former member loses access",requests.get(args.url+event,headers=second).status_code==403)
    check("captain can disband reopened team",requests.post(node+url+"/disband",headers=student).ok)
    check("disband clears membership",not requests.get(args.url+event,headers=student).json()["data"]["teams"])
    repeat=requests.post(node+event+"/teams",headers=student,json={"name":"接口验收","capacity":2})
    repeat.raise_for_status()
    requests.post(node+"/api/join",headers=second,data={"id":3}).raise_for_status()
    retry=event+"/teams/"+repeat.json()["data"]
    requests.post(node+retry+"/join",headers=second).raise_for_status()
    with concurrent.futures.ThreadPoolExecutor(2) as race:
        finalize=race.submit(requests.post,node+retry+"/finalize",headers=student)
        refund=race.submit(requests.post,args.url+"/api/cancel",headers=second,data={"id":3})
        check("concurrent refund commits",refund.result().ok and finalize.result().status_code in (200,409))
    result=requests.get(node+event,headers=host).json()["data"]["teams"][0]
    check("cross-node refund wins against finalization",result["members"]==1 and result["stage"]=="forming")
    additions=json.loads((pathlib.Path(__file__).resolve().parents[1]/"ui/src/venueExtensions.json").read_text("utf8"))
    points=requests.get(assets+"campus-geo.json").json()["pois"]
    def keys(items):
        return {(v["id"],v["name"]) for v in items}
    check("six core venues and four distinct mapped extensions match the directory",
          len(buildings)==6 and len(additions)==4 and len(catalog)==10
          and len({v["id"] for v in catalog})==len({v["name"] for v in catalog})==10
          and keys(buildings+additions)==keys(catalog))
    check("every extension has a real map anchor",all(any(p["name"]==v["name"] and
          p["anchor"]==v["anchor"] for p in points) for v in additions))
    check("all flat map pins match projected model coordinates",set(pins)=={b["id"] for b in buildings} and all(pins[b["id"]]["name"]==b["name"] and abs(pins[b["id"]]["x"]-b["guidePixel"][0]*100/2336)<0.01 and abs(pins[b["id"]]["y"]-b["guidePixel"][1]*100/1652)<0.01 for b in buildings))
    extra="QA-"+uuid.uuid4().hex+"-venue"
    admin=login("admin")
    payload={"name":extra,"seats":40,"availability":"open"}
    check("club cannot extend the venue directory",requests.post(node+"/api/venueSave",headers=owner,data=payload).status_code==403)
    check("admin can register an additional venue",requests.post(node+"/api/venueSave",headers=admin,data=payload).ok)
    check("other node accepts the newly registered venue",requests.post(args.url+"/api/create",headers=owner,data={"place":extra,"title":"QA-"+uuid.uuid4().hex,"capacity":2}).ok)
    venue="讲堂群"
    response=requests.post(node+"/api/create",headers=owner,data={"place":venue,"title":"讲堂群空间导航验收","starts":now+86400,"ends":now+90000})
    response.raise_for_status();room_id=response.json()["id"]
    for action,auth in [("submit",owner),("approve",admin)]:
        requests.post(node+"/api/"+action,params={"id":room_id},headers=auth).raise_for_status()
    def room_row():
        return next(e for e in requests.get(args.url+"/api/board").json()["events"] if e["id"]==room_id)
    payload={"venue":venue,"floor":2,"room":"验收教室","revision":room_row()["revision"]}
    room_url=node+"/api/v2/events/"+str(room_id)+"/room"
    check("student cannot assign classrooms",requests.put(room_url,headers=student,json=payload).status_code==403)
    check("host assigns floor and room",requests.put(room_url,headers=owner,json=payload).ok)
    check("other node publishes saved floor and room",room_row()["floor_no"]==2 and room_row()["room_name"]=="验收教室")
    check("stale floor edits refused",requests.put(room_url,headers=owner,json=payload).status_code==409)
    payload.update(floor=0,room="",revision=room_row()["revision"])
    check("clearing classroom removes floor from public snapshot",requests.put(room_url,headers=owner,json=payload).ok and room_row()["floor_no"] is None)
    ids=[]
    small=next(v for v in additions if v["id"]=="tdw-futsal")
    over=requests.post(node+"/api/create",headers=owner,data={"place":small["name"],"capacity":small["seats"]+1,"title":"QA-"+uuid.uuid4().hex,"starts":now,"ends":now+240})
    check("extension capacity is enforced",over.status_code==400)
    for place in places:
        r=requests.post(node+"/api/create",headers=owner,data={"place":place,"capacity":2,"title":"QA-"+uuid.uuid4().hex+"-spring","starts":now,"ends":now+240})
        r.raise_for_status();ids.append(r.json()["id"])
    res=[{"kind":"device","key":"qa-projector"},{"kind":"duty","key":"s001"}]
    def schedule(idx,starts,ends,rev):
        return requests.put(node+"/api/v2/events/"+str(ids[idx])+"/schedule",headers=owner,json={"venue":places[idx],"starts":starts,"ends":ends,"resources":res,"revision":rev})
    check("atomic schedule saved",schedule(0,now,now+240,1).ok)
    check("other venue cannot claim occupied resources",schedule(1,now,now+240,1).status_code==409)
    check("adjacent resource windows accepted",schedule(1,now+240,now+480,1).ok)
    check("stale schedule revision rejected",schedule(1,now+240,now+480,1).status_code==409)
    unknown="unregistered-"+uuid.uuid4().hex
    check("unregistered venue rejected on create", requests.post(node+"/api/create",headers=owner,data={"place":unknown,"title":"venue validation"}).status_code==400)
    check("unregistered venue rejected on edit", requests.post(node+"/api/edit",params={"id":ids[0]},headers=owner,data={"place":unknown}).status_code==400)
    booking=requests.post(node+"/api/create",headers=owner,data={"place":"体育馆","starts":now+7200,"ends":now+7600,"title":"体育馆单人训练体验","capacity":1})
    booking.raise_for_status();eid=booking.json()["id"]
    for action,acting in (("submit",owner),("approve",host)):
        requests.post(node+"/api/"+action,headers=acting,data={"id":eid}).raise_for_status()
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        receipts=list(pool.map(lambda pair:requests.post(pair[0]+"/api/join",headers=pair[1],data={"id":eid}),[(args.url,student),(node,second)]))
    check("one physical seat under concurrent cross-node booking",all(r.ok for r in receipts) and sorted(r.json()["ticketState"] for r in receipts)==["booked","waiting"])
    winner=student if receipts[0].json()["ticketState"]=="booked" else second
    check("transactional seat release",requests.post(node+"/api/cancel",headers=winner,data={"id":eid}).ok)
    waiting=second if winner is student else student
    state=requests.get(node+"/api/state",headers=waiting).json()
    check("waitlist promoted after release",any(int(t["event_id"])==eid and t["state"]=="booked" for t in state["mine"]))
    gate=login("gate")
    uid="s001" if waiting is student else "s002"
    def att(base,who,op,**fields):
        return requests.post(base+"/api/attendance/"+op,headers=who,data=dict(id=eid,**fields),timeout=12)
    rule=att(node,host,"status").json()
    stamp=rule["serverTime"]
    cfg=dict(mode="personal",entrance="体育馆入口",revision=rule["revision"],register=stamp-60,show=stamp-30,start=stamp-20,stop=stamp+600)
    check("admin config replicated to gate",att(args.url,host,"configure",**cfg).ok and att(node,gate,"status").json()["entrance"]==cfg["entrance"])
    check("stale rule rejected",att(node,host,"configure",**cfg).status_code==400)
    manual=dict(student=uid,reason="设备故障",entrance=cfg["entrance"])
    check("student cannot manually check in",att(node,waiting,"manual",**manual).status_code==403)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        attempts=list(pool.map(lambda base:att(base,gate,"manual",**manual).json(),[node,args.url]))
    check("manual concurrent retry same receipt",sorted(x["status"] for x in attempts)==["accepted","already"] and attempts[0]["receiptId"]==attempts[1]["receiptId"])
    def totals(n):
        entries=att(node,gate,"status").json()["entries"]
        event_row=next(e for e in requests.get(args.url+"/api/board").json()["events"] if e["id"]==eid)
        return sum(int(e["total"]) for e in entries)==event_row["arrived"]==n
    check("gate and board reconcile after manual",totals(1))
    def record():
        return att(node,host,"lookup",student=uid).json()["records"][0]
    rec=record()
    correction=dict(student=uid,ticket=rec["ticket_id"],processed=rec["processed"],version=rec["correction_version"],reason="核对后更正")
    check("gate cannot correct",att(args.url,gate,"correct",**correction).status_code==403)
    check("admin correction reconciles both nodes",att(args.url,host,"correct",**correction).ok and totals(0))
    check("duplicate correction rejected",att(node,host,"correct",**correction).status_code==400)
    att(node,gate,"manual",**manual).raise_for_status()
    fresh=record()
    correction["processed"]=fresh["processed"]
    check("old correction version cannot undo replacement even with matching timestamp",fresh["correction_version"]==1 and att(args.url,host,"correct",**correction).status_code==400 and totals(1))
    timed=requests.post(node+"/api/create",headers=owner,data={"place":"体育馆","starts":now+9000,"ends":now+9600,"title":"递补确认演练","capacity":1,"offer_seconds":3600})
    timed.raise_for_status()
    timed_id=timed.json()["id"]
    for action,actor in (("submit",owner),("approve",host),("join",second),("join",student),("cancel",second)):
        requests.post(node+"/api/"+action,headers=actor,data={"id":timed_id}).raise_for_status()
    held=next(t for t in requests.get(args.url+"/api/state",headers=student).json()["mine"] if t["event_id"]==timed_id)
    check("timed seat held for student",held["state"]=="offered" and held["expires"]>time.time())
    check("stale ticket cannot release new seat",requests.post(args.url+"/api/cancel",headers=student,data={"id":timed_id,"ticketId":held["ticket_id"]+1}).status_code==400)
    legacy=requests.get(node+"/compat/board-metrics",headers=host)
    check("legacy dashboard and replica header",legacy.ok and legacy.headers.get("X-Read-Source") in {"replica","local-h2"})
    check("actuator readiness",requests.get(node+"/actuator/health").json().get("status")=="UP")
    for name,member in [("plan.docx","word/document.xml"),("review.xlsx","xl/worksheets/sheet2.xml")]:
        resp=requests.get(node+event+"/exports/"+name,headers=host);resp.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(resp.content)) as archive:
            payload=archive.read(member)
            check(name+" artifact",bool(payload) and (name.endswith("docx") or b"COUNTIF" in payload))
    check("logout propagates",requests.post(args.url+"/api/auth/logout",headers=student).ok and requests.get(node+"/api/auth/me",headers=student).status_code in (401,403))
if __name__=="__main__":main()
