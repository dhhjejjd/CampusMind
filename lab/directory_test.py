from .venue_test import bridge
import json

def scenario(base,run,create,publish,post,state,api,denied):
    event=create("比选")
    publish(event)
    initial=next(e["place"] for e in state("club")["events"] if e["id"]==event)
    def tool(name,**args):
        result=bridge(base,"club",[(name,args)])[0]
        assert not result.get("isError"),f"venue tool failed: {name}"
        return json.loads(result["content"][0]["text"])
    def save(label,seats=20,equipment="投影,无障碍入口",availability="open",**extra):
        return post("venueSave","admin",name=run+"-"+label,seats=seats,equipment=equipment,availability=availability,directions="请走南入口",**extra)["id"]
    # Use a three-seat activity to exercise a physically smaller venue.
    post("edit","admin",event,place=next(e["place"] for e in state("club")["events"] if e["id"]==event),capacity=3)
    target=save("可用");save("维护",availability="maintenance");save("容量",seats=2)
    save("缺资料",equipment="投影");save("时段")
    publish(create("占用",venue=run+"-时段"))
    denied(lambda:post("venueSave","club",name="X"),403)
    needs="投影,无障碍入口"
    results=tool("compare_venues",event=event,needs=needs)
    scoped=[r for r in results if r["name"].startswith(run+"-")]
    assert len(scoped)==5 and [r["id"] for r in scoped if not r["reasons"]]==[target]
    def preview():
        return tool("preview_move",event=event,venue=target,needs=needs)
    def submit():
        p=preview()
        tool("submit_preview",event=event,preview=p["preview"])
        tool("submit_preview",event=event,preview=p["preview"])
        return next(b["id"] for b in state("club")["changes"] if b["event_id"]==event)
    stale=preview()
    post("join","s001",event)
    denied(lambda:post("venueSubmit","club",event,preview=stale["preview"]),400)
    post("join","s002",event)
    batch=submit()
    save("可用",availability="maintenance",venue=target,version=1)
    denied(lambda:post("venueApprove","admin",event,batch=batch),400)
    assert next(e["place"] for e in state("club")["events"] if e["id"]==event)==initial
    save("可用",venue=target,version=2)
    assert submit()==batch
    post("venueApprove","admin",event,batch=batch)
    task=next(t for t in state("s001")["moveTasks"] if t["event_id"]==event)
    assert task["directions"]=="请走南入口"
    post("ack","s001",event,notice=task["notice"])
    assert all(t["event_id"]!=event for t in state("s001")["moveTasks"])
    route=f"venueRoster?id={event}&batch={batch}"
    denied(lambda:api(route,"club2"),403)
    entries=api(route,"club")[0]
    assert sum(e["ack"] for e in entries)==1 and sum(e["remindable"] for e in entries)==1
    post("cancel","s002",event)
    entries=api(route,"club")[0]
    assert len(entries)==2 and sum(e["remindable"] for e in entries)==0
    return {"compared":len(scoped),"eligible":1,"stale_preview_refused":True,"maintenance_at_approval_refused":True,"receipt_denominator":2,"confirmed":1,"remindable_after_withdrawal":0}
