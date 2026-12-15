"""Exercise the packaged MCP adapter as a real child process and the same HTTP backend."""
import json
import os
import pathlib
import subprocess
import sys

def bridge(base, account, calls):
    env = dict(os.environ,CAMPUS_BASE=base,CAMPUS_USER=account,CAMPUS_PASSWORD=json.loads(pathlib.Path(os.environ["CAMPUS_TEST_CREDENTIALS"]).read_text("utf8"))[account])
    requests = [("initialize",{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"qa","version":"1"}}),("tools/list",{})]
    requests += [("tools/call",{"name":name,"arguments":args}) for name,args in calls]
    lines = [json.dumps(dict(jsonrpc="2.0",id=i,method=m,params=p)) for i,(m,p) in enumerate(requests)]
    lines.insert(1,json.dumps(dict(jsonrpc="2.0",method="notifications/initialized")))
    p=subprocess.run([sys.executable,str(pathlib.Path(__file__).with_name("campus_mcp.py"))],input="\n".join(lines)+"\n",text=True,capture_output=True,timeout=30,env=env,check=True)
    answers=[json.loads(line)["result"] for line in p.stdout.splitlines()]
    assert answers[0]["protocolVersion"]=="2025-06-18" and {"activities","request_move","compare_venues","preview_move","submit_preview"} <= {t["name"] for t in answers[1]["tools"]}
    return answers[2:]

def scenario(base,run,create,publish,post,state,denied):
    eid=create("venue")
    publish(eid)
    for who in ("s001","s002"):
        post("join",who,eid)
    def batch(place):
        return next(b for b in state("club")["changes"] if b["event_id"]==eid and b["new_place"]==place)
    def notices(who):
        return [n for n in state(who)["notices"] if n["event_id"]==eid]
    def tool(name,**args):
        return bridge(base,"club",[(name,args)])[0]
    p1,p2,p3=["图书馆东馆","讲堂群","体育馆"]
    for place in (p1,p2):
        assert not tool("request_move",event=eid,place=place).get("isError")
        b=batch(place)
        denied(lambda:post("venueApprove","club",eid,batch=b["id"]),403)
        post("venueApprove","admin",eid,batch=b["id"])
        post("venueApprove","admin",eid,batch=b["id"])
        assert batch(place)["recipients"]==2
        if place==p1:
            post("ack","s001",eid,notice=notices("s001")[0]["id"])
    assert batch(p1)["acknowledged"]==1 and batch(p2)["acknowledged"]==0
    post("ack","s002",eid,notice=notices("s002")[0]["id"])
    for _ in range(2):
        assert not tool("remind_pending",event=eid,batch=batch(p2)["id"]).get("isError")
    assert len(notices("s001"))==3 and len(notices("s002"))==2
    post("ack","s001",eid,notice=notices("s001")[0]["id"])
    assert batch(p2)["acknowledged"]==2 and batch(p2)["reminded"]==1
    assert tool("remind_pending",event=eid,batch=batch(p1)["id"]).get("isError")
    post("venueRequest","club",eid,place=p3)
    conflict=create("collision",venue=p3)
    publish(conflict)
    denied(lambda:post("venueApprove","admin",eid,batch=batch(p3)["id"]),400)
    assert batch(p3)["status"]=="pending"
    assert not any(b["event_id"]==eid for b in state("club2")["changes"])
    assert bridge(base,"club2",[("request_move",dict(event=eid,place=p3))])[0].get("isError")
    return {"batches_approved":2,"first_batch_ack":1,"second_batch_ack":2,"unique_reminders":1,"late_conflict_rejected":True,"mcp_stdio":True}
