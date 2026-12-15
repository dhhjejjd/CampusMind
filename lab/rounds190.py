"""Isolated cross-node test. A new shared H2, synthetic accounts and two disposable Tomcats only."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

import psutil
import station_checks190
from plan_save175 import BLOCKED, ROOT, require
from rounds188 import Campus, Event, UI_PAIR
from rounds189 import command, count_new, receipts, reschedule, window_for

sys.path.insert(0, str(ROOT / "android/tools"))
import lab176 as nodes


def check(data, first, second):
    site=Campus(first, data/"private-accounts.json")
    other=copy.copy(site)
    other.port=second
    require(other.call("club","/api/state")["mode"]=="本机集成","authenticated second node required")
    event=Event(site,25,UI_PAIR)
    env=dict(nodes.env)
    if os.environ.get("CAMPUS_BROWSER"):
        env["CAMPUS_BROWSER"]=os.environ["CAMPUS_BROWSER"]
    cp=os.pathsep.join(map(str,[data,nodes.tools/"json.jar"]))

    def mobile(mode):
        sp.run(["java","-cp",cp,"app.campusmind.mobile.RoundProbe",str(data),str(first),str(second),
                str(event.id),mode],check=True,timeout=60,env=env)

    def browser(mode):
        sp.run(["node","lab/rounds190.cjs"],env=dict(env,CAMPUS_FIXTURE_PORT=str(first),
               CAMPUS_UI_ACCOUNTS=str(site.vault),CM_EVENT_ID=str(event.id),CM_ROUND_STEP=mode),
               check=True,timeout=75)

    initial=event.notices()
    plan=event.send("club",event.invite())
    mobile("vote")
    partial=event.status()
    require(partial["agreeCount"]==1 and partial["stage"]=="pending","mobile vote visible to organizer")
    browser("agree")
    ready=other.api("club",f"/api/rounds?id={event.id}")
    require(ready["stage"]=="ready" and ready["agreeCount"]==2,"browser vote visible on node 2")
    require(ready["planId"]==plan["planId"],"same proposal")
    payload=command(event,ready)
    barrier=threading.Barrier(2,timeout=10)
    def confirm(node):
        barrier.wait()
        return node.api("club","/api/rounds",payload)
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=pool.map(confirm,[site,other])
    require(a["version"]==b["version"]==ready["version"]+1,"once across nodes")
    window=window_for(event)
    ids=receipts(event,a,window)
    alternate=copy.copy(event)
    alternate.site=other
    require(ids==receipts(alternate,b,window),"all four personal IDs match across nodes")
    count_new(event,initial,[1,1,2,2])
    expected={k:v for k,v in zip(event.students,ids) if k in ("s001","s002","s003")}
    (data/"expected.json").write_text(json.dumps(expected),encoding="utf-8")
    mobile("read")
    browser("read")
    require(event.facts()==event.original,"no original booking or schedule changed")
    print("PASS cross-node confirmation serialized, 2 invitations, 4 notices, 4 receipts, original tickets intact",flush=True)
    reschedule(event,"PC-02")
    mobile("stale")
    browser("stale")
    print("PASS reassigned resource hides station and receipt on both clients",flush=True)
    station_checks190.verify(site,other)


def run():
    jar=nodes.tools/"json.jar"
    require(hashlib.sha256(jar.read_bytes()).hexdigest()=="3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed","verified org.json 20240303 required")
    ports=[int(nodes.pick()) for _ in range(4)]
    require(len(set(ports))==4 and BLOCKED.isdisjoint(ports) and min(ports)>1024,"fresh ephemeral ports")
    first,second,nodes.rmi,nodes.svc=map(str,ports)
    nodes.children=[]
    print("WAR SHA256",hashlib.sha256((ROOT/"target/ROOT.war").read_bytes()).hexdigest(),flush=True)
    with tempfile.TemporaryDirectory(prefix="cm175-") as tmp:
        data=Path(tmp)
        nodes.env.update(CAMPUS_SECRET_DIR=tmp,CAMPUS_ATTENDANCE_ENV="synthetic190")
        sp.run(["javac","--release","17","-proc:none","-encoding","UTF-8","-cp",str(jar),"-d",tmp,
                "android/src/Api.java","android/src/RoundApi.java","android/tools/RoundProbe.java"],check=True)
        try:
            nodes.start(first,data,[])
            db=None
            for child in psutil.Process(nodes.children[0].pid).children():
                args=child.cmdline()
                if "org.h2.tools.Server" in args:
                    db=args[args.index("-tcpPort")+1]
            require(db and db.isdecimal(),"new shared H2 required")
            nodes.start(second,data/"secondary",["--second","--shared-h2-port",db])
            check(data,int(first),int(second))
        finally:
            for p in reversed(nodes.children):
                if p.poll() is not None:
                    continue
                owner=psutil.Process(p.pid)
                children=owner.children(recursive=True)
                for proc in [owner,*reversed(children)]:
                    try: proc.terminate()
                    except psutil.NoSuchProcess: pass
                _,alive=psutil.wait_procs([owner,*children],timeout=8)
                for proc in alive:
                    try: proc.kill()
                    except psutil.NoSuchProcess: pass
                require(not psutil.wait_procs(alive,timeout=5)[1],"temporary shutdown")
    print("PASS two temporary services stopped and data removed",flush=True)


if __name__=="__main__":
    run()
