"""Real personal plan contract test for a disposable, empty-plan H2 teaching fixture.

Recommended: python lab/plan_save175.py --isolated
Or point CAMPUS_TEST_CREDENTIALS to the temporary fixture's JSON and use --port PORT.
Never target a regular preview. External fixture mode leaves test-only audit/revision rows.
"""
import argparse
import concurrent.futures
import contextlib
import hashlib
import json
import os
from pathlib import Path
import uuid
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib import error, parse, request

ROOT = Path(__file__).resolve().parents[1]
PLAN = "/compat/personal-plan"
BLOCKED = {18080, 18081, 18082, 18088, 18880}
STUDENTS = ("s001", "s002")


def require(test, label):
    if not test:
        raise AssertionError(label)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def call(port, path, token="", form=None, expected=(200,)):
    data = None if form is None else parse.urlencode(form).encode("ascii")
    req = request.Request("http://127.0.0.1:"+str(port)+path, data=data)
    if token:
        req.add_header("Authorization", "Bearer "+token)
    op = request.build_opener(request.ProxyHandler({}), NoRedirect())
    try:
        response = op.open(req, timeout=12)
    except error.HTTPError as exc:
        response = exc
    with response:
        status = response.status
        require(status in expected, f"{req.get_method()} {path.split('?')[0]} got {status} expected {expected}")
        # Cache semantics belong to the personal-plan contract only. Some
        # isolated suites reuse this transport helper for profile/card APIs.
        if PLAN == "/compat/personal-plan" and path.startswith(PLAN) and status == 200:
            require("no-store" in response.headers.get("Cache-Control", ""), "personal plan must not be cached")
            require(response.headers.get("Pragma") == "no-cache", "personal plan must set pragma")
            vary = {value.strip().lower() for value in response.headers.get("Vary", "").split(",")}
            require("authorization" in vary, "personal plan must vary by identity")
        raw = response.read()
        return status, json.loads(raw) if raw and status == 200 else None


def checks(port, credentials):
    passwords = json.loads(credentials.read_text("utf-8-sig"))
    sessions = {}
    def get(user, path=PLAN):
        return call(port, path, sessions[user])[1]
    def post(user, values, expected=(200,)):
        return call(port, PLAN, sessions[user], values, expected)
    def ticket_snapshot(user):
        state = get(user, "/api/state")
        return (sorted((t["ticket_id"], t["event_id"], t["state"], t["expires"]) for t in state["mine"]),
                sorted((e["id"],e["booked"],e["waiting"],e["offered"],e["arrived"]) for e in state["events"]))
    try:
        staff=("club","admin","gate",*(u for u in ("operations","reviewer") if u in passwords))
        for uid in (*STUDENTS, *staff, "s999"):
            sessions[uid] = call(port, "/api/auth/login", form={"user":uid, "password":passwords[uid]})[1]["token"]
        a,b=STUDENTS
        state = get(a, "/api/state")
        require(state.get("mode")=="本机集成", "expected H2 profile")
        initial={u:get(u) for u in (*STUDENTS, "s999")}
        require(all(not x["saved"] and x["revision"]==0 for x in initial.values()), "expected unused synthetic plans")
        require(initial[a]["eligible"] and initial[b]["eligible"] and not initial["s999"]["eligible"], "eligibility fixture")
        before={u:ticket_snapshot(u) for u in STUDENTS}
        booked={u:{x[1] for x in before[u][0]} for u in STUDENTS}
        require(booked[a]=={3} and booked[b]=={3,4}, "unexpected teaching ticket fixture")
        events={e["id"]:e for e in state["events"] if e["phase"]=="live" and e["starts"]>state["updated"]//1000}
        require({1,3,4}<=set(events), "missing future events")
        def payload(event, rev):
            return {"revision":rev,"ids":str(event),"versions":str(events[event]["revision"])}
        def unchanged():
            require(before=={u:ticket_snapshot(u) for u in STUDENTS}, "ticket states or event counts changed")
        filters={"action":"journey","q":"未来七天帮我排行程","thread":str(uuid.uuid4()),"requestId":str(uuid.uuid4())}
        call(port,"/student-chat.jsp",sessions[a],filters,(403,))
        for uid in staff:
            call(port,"/student-chat.jsp",sessions[uid],filters,(403,))
            call(port,"/api/agent/chat/stream",sessions[uid],filters,(403,))
        print("PASS missing consent and staff separation on both chat endpoints",",".join(staff),flush=True)
        for uid in staff:
            call(port,PLAN,sessions[uid],expected=(403,))
            post(uid,payload(1,0),(403,))
        call(port,PLAN,expected=(401,403))
        call(port,PLAN,form=payload(1,0),expected=(401,403))
        post("s999",payload(1,0),(400,))
        require(initial["s999"]==get("s999"),"ineligible student saved a plan")
        print("PASS guest / club / admin / gate read and write denied, ineligible save refused",flush=True)
        _,saved=post(a,payload(1,0))
        require(saved["revision"]==1 and len(saved["saved"])==1,"expected first revision")
        snapshot=saved["saved"][0]
        require(all(snapshot[k]==events[1][k] for k in ("id","title","place","starts","ends","phase","revision")),"snapshot differs")
        current=get(a)
        require(current["saved"]==saved["saved"] and current["revision"]==1,"round trip")
        unchanged()
        require(get(b,PLAN+"?student=s001&uid=s001")==initial[b],"foreign plan read")
        _,second=post(b,dict(payload(3,0),student=a,uid=a))
        require(second["saved"][0]["id"]==3 and get(a)==current and get(b)["saved"]==second["saved"],"account separation failed")
        print("PASS round-trip, private/no-store, account-specific read and write isolation",flush=True)
        post(a,payload(4,0),(409,))
        post(a,dict(payload(4,1),versions=str(events[4]["revision"]-1)),(409,))
        post(a,dict(payload(4,1),versions="1,2"),(400,))
        post(a,dict(payload(4,1),ids="2"),(400,))
        require(get(a)==current,"rejected request changed stored snapshot")
        unchanged()
        print("PASS stale plan and stale event both 409, malformed versions and unpublished event denied",flush=True)
        gate=threading.Barrier(2)
        def submit(event):
            gate.wait(10)
            return event,post(a,payload(event,1),(200,409))[0]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            replies=list(pool.map(submit,[3,4]))
        require(sorted(code for _,code in replies)==[200,409],"expected one successful writer")
        final=get(a)
        require(final["revision"]==2 and final["saved"][0]["id"]==next(i for i,s in replies if s==200),"winner not preserved")
        unchanged()
        for uid,rev in ((a,2),(b,1)):
            post(uid,{"revision":rev,"ids":""})
            result=get(uid)
            require(not result["saved"] and result["revision"]==rev+1,"clear failed")
        unchanged()
        print("PASS concurrent writers 200/409, clears and saves left both ticket snapshots and event counters unchanged",flush=True)
    finally:
        for token in sessions.values():
            with contextlib.suppress(Exception):
                call(port,"/api/auth/logout",token,{})


def isolated(browser=False):
    import psutil
    tomcat=Path(os.getenv("CM_TOMCAT", ROOT.parent/"tomcat/apache-tomcat-10.1.34")).resolve()
    h2=Path(os.getenv("CM_H2", Path.home()/".m2/repository/com/h2database/h2/2.2.224/h2-2.2.224.jar")).resolve()
    require(h2.is_file() and (tomcat/"conf/server.xml").is_file(),"provide CM_H2 and CM_TOMCAT")
    ports=[]
    while len(ports)<3:
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            x=s.getsockname()[1]
            if x not in BLOCKED and x not in ports:ports.append(x)
    port,rmi,svc=ports
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("CAMPUS_","AI_","DASHSCOPE","DEEPSEEK","OPENAI","OLLAMA","DIFY","CM_"))}
    env.update(CAMPUS_SECRET_DIR=str(ROOT/"work"/("unconfigured-"+uuid.uuid4().hex)),CAMPUS_ATTENDANCE_ENV="synthetic175",PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory(prefix="cm175-") as tmp:
        cmd=[sys.executable,"-B","local_run.py","--tomcat",str(tomcat),"--h2",str(h2),"--data",tmp,
             "--port",str(port),"--rmi-port",str(rmi),"--rmi-service-port",str(svc)]
        print("fixture",port,"WAR SHA256",hashlib.sha256((ROOT/"target/ROOT.war").read_bytes()).hexdigest(),flush=True)
        p=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
        parent=psutil.Process(p.pid)
        try:
            deadline=time.monotonic()+170
            while time.monotonic()<deadline:
                require(p.poll() is None,"fixture exited during startup")
                try:
                    if isinstance(call(port,"/api/board")[1]["events"],list):break
                except (OSError,AssertionError,ValueError):pass
                time.sleep(.6)
            else:raise AssertionError("fixture readiness timeout")
            credentials=Path(tmp)/"private-accounts.json"
            checks(port,credentials)
            if browser:
                subprocess.run(["node","lab/plan-browser175.cjs"],cwd=ROOT,check=True,timeout=100,
                    env=dict(env,CAMPUS_FIXTURE_PORT=str(port),CAMPUS_UI_ACCOUNTS=str(credentials)))
        finally:
            if p.poll() is None:
                owned=parent.children(recursive=True)
                for child in [parent,*reversed(owned)]:
                    with contextlib.suppress(psutil.NoSuchProcess):child.terminate()
                _,alive=psutil.wait_procs(owned+[parent],timeout=7)
                for child in alive:
                    with contextlib.suppress(psutil.NoSuchProcess):child.kill()
                require(not psutil.wait_procs(alive,timeout=5)[1],"fixture shutdown failed")
            p.wait(timeout=5)
    print("PASS disposable service stopped and temporary files removed",flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--isolated",action="store_true")
    mode.add_argument("--port",type=int,help="disposable local_run.py H2 fixture only")
    ap.add_argument("--browser",action="store_true",help="run Edge on the disposable fixture only")
    args=ap.parse_args()
    if args.browser and not args.isolated:ap.error("--browser requires --isolated")
    if args.isolated:isolated(args.browser)
    else:
        if args.port in BLOCKED or not 1024<args.port<=65535:ap.error("regular preview or invalid port refused")
        if not os.environ.get("CAMPUS_TEST_CREDENTIALS"):ap.error("set CAMPUS_TEST_CREDENTIALS to the temporary test JSON")
        checks(args.port,Path(os.environ["CAMPUS_TEST_CREDENTIALS"]))
