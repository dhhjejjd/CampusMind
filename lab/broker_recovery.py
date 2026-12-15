"""Pause only the explicitly named native campuslab queue for a recovery exercise."""
import argparse, base64, json, os, pathlib, subprocess, time, urllib.parse, urllib.request, uuid
from test_login import token
p=argparse.ArgumentParser();p.add_argument("ctl");p.add_argument("mysql");p.add_argument("report");a=p.parse_args()
run="QA-"+uuid.uuid4().hex; base="http://127.0.0.1:18080/api/"
def submit(op,actor,**args):
    req=urllib.request.Request(base+op,data=urllib.parse.urlencode(args).encode())
    req.add_header("Authorization","Bearer "+token(actor))
    return json.load(urllib.request.urlopen(req,timeout=10))
def ctl(command):subprocess.run([a.ctl,"-n","campuslab@localhost","--erlang-cookie",os.environ["CAMPUS_ERLANG_COOKIE"],command],check=True,timeout=55,stdout=subprocess.DEVNULL)
def sent(id):
    cmd=[a.mysql,"--no-defaults","--host=127.0.0.1","--port=19361","-uroot","-N","campus","-e",f"SELECT sent FROM outbox WHERE event_id={int(id)} AND action='/create'"]
    return subprocess.check_output(cmd).decode().strip()
try:
    ctl("stop_app")
    try:
        id=submit("create","club",title=run+"-offline",place="南教楼",capacity=2)["id"];before=sent(id);assert before=="0",before
    finally:ctl("start_app")
    start=time.monotonic()
    while time.monotonic()-start<20 and sent(id)!="1":time.sleep(.15)
    after=sent(id);assert after=="1",after
    result=dict(status="PASS",pending_while_broker_stopped=before,confirmed_after_restart=after,seconds_after_start=round(time.monotonic()-start,3))
except Exception as e:result=dict(status="FAIL",error=str(e))
finally:
    submit("cleanup","admin",run=run)
    pathlib.Path(a.report).write_text(json.dumps(result,indent=2),"utf8")
print(result);raise SystemExit(result["status"]!="PASS")

