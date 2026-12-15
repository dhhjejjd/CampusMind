"""Probe only the cache keys of a new QA activity on the native distributed lab."""
from concurrent.futures import ThreadPoolExecutor
import json, os, pathlib, socket, sys, urllib.parse, urllib.request, uuid
from test_login import token
base=os.environ.get("CAMPUS_URL","http://127.0.0.1:18080")
run="QA-"+uuid.uuid4().hex
def call(path, actor=None, **data):
    req=urllib.request.Request(base+"/api/"+path,data=urllib.parse.urlencode(data).encode() if actor else None,
        headers={"Authorization":"Bearer "+token(actor)} if actor else {})
    with urllib.request.urlopen(req,timeout=12) as r:return json.load(r),r.headers
try:
    eid=call("create","club",title=run+"-cache",place="南教楼",capacity=2)[0]["id"]
    for action,actor in (("submit","club"),("approve","admin")):call(action+"?id="+str(eid),actor)
    e=next(e for e in call("state")[0]["events"] if e["id"]==eid)
    with socket.create_connection(("127.0.0.1",int(os.environ.get("CAMPUS_CACHE_PORT","11221"))),timeout=4) as sk:
        sk.sendall(f"delete event:{eid}:{e['revision']}\r\n".encode())
        assert sk.makefile("rb").readline().strip() in (b"DELETED",b"NOT_FOUND")
    def read():return call(f"detail?id={eid}")
    value,h=read();assert value[0]["place"]=="南教楼" and h["X-Cache"]=="MISS"
    assert read()[1]["X-Cache"]=="HIT"
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures=[pool.submit(read) for i in range(20)]
        call("venueRequest?id="+str(eid),"club",place="讲堂群")
        req=urllib.request.Request(base+"/api/state",headers={"Authorization":"Bearer "+token("admin")})
        with urllib.request.urlopen(req) as response: changes=json.load(response)["changes"]
        batch=next(b["id"] for b in changes if b["event_id"]==eid and b["status"]=="pending")
        call("venueApprove?id="+str(eid),"admin",batch=batch)
        for f in futures:f.result()
        after=list(pool.map(lambda _:read()[0][0]["place"],range(16)))
    assert set(after)=={"讲堂群"}
    pathlib.Path(sys.argv[1]).write_text(json.dumps(dict(status="本地验证通过",deleted_qa_key=True,first="MISS",second="HIT",racing_reads=20,post_commit_correct=len(after)),ensure_ascii=False,indent=2),"utf8")
finally:call("cleanup","admin",run=run)
