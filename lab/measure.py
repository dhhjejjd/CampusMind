"""Wire-size comparison and load metadata for a stable demo dataset."""
import gzip
import base64, concurrent.futures, http.client, json, math, pathlib, platform, statistics, sys, time
import argparse
parser=argparse.ArgumentParser()
parser.add_argument("report");parser.add_argument("--seconds",type=float,default=5);parser.add_argument("--concurrency",type=int,default=8)
parser.add_argument("--base",default="http://127.0.0.1:18080")
parser.add_argument("--environment",default="unspecified deployment")
options=parser.parse_args()
if options.seconds<=0 or options.concurrency<1:parser.error("duration and concurrency must be positive")
from urllib.parse import urlsplit
endpoint=urlsplit(options.base)
if endpoint.scheme not in ("http","https") or not endpoint.hostname:parser.error("invalid HTTP base")
connection_type=http.client.HTTPSConnection if endpoint.scheme=="https" else http.client.HTTPConnection
host,port=endpoint.hostname,endpoint.port
def get(path,headers=None):
    c=connection_type(host,port,timeout=8)
    try:
        t=time.perf_counter();c.request("GET",endpoint.path.rstrip("/")+path,headers=headers or {});r=c.getresponse();body=r.read()
        assert r.status==200,r.status
        return body,r.getheader("Content-Encoding"),1000*(time.perf_counter()-t)
    finally:c.close()
s=json.loads(get("/api/board")[0])
sizes={}
for path in ["/","/vue.js","/echarts.js","/api/state"]:
    raw,_,_=get(path);z,encoding,_=get(path,{"Accept-Encoding":"gzip"})
    assert encoding=="gzip"
    decoded=gzip.decompress(z)
    if path.startswith("/api/"):
        left,right=json.loads(raw),json.loads(decoded);left.pop("updated");right.pop("updated");assert left==right
    else:assert decoded==raw
    sizes[path]=dict(raw_bytes=len(raw),wire_bytes=len(z),encoding=encoding)
duration=options.seconds;workers=options.concurrency
deadline=time.perf_counter()+duration
def load(_):
    times=[];errors=0
    while time.perf_counter()<deadline:
        try:times.append(get("/api/state")[2])
        except Exception:errors+=1
    return times,errors
start=time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(workers) as pool:samples=list(pool.map(load,range(workers)))
times=sorted(t for ts,e in samples for t in ts);errors=sum(e for ts,e in samples);elapsed=time.perf_counter()-start
def pct(p):return round(times[math.ceil(len(times)*p)-1],2)
report=dict(system=platform.platform(),python=platform.python_version(),endpoint="/api/state",concurrency=workers,elapsed_sec=round(elapsed,3),requests=len(times)+errors,errors=errors,error_rate=errors/(len(times)+errors),p50_ms=pct(.50),p95_ms=pct(.95),p99_ms=pct(.99),scope=options.environment,base=options.base,events=len(s["events"]),tickets=sum(e["booked"]+e["waiting"]+e["offered"] for e in s["events"]),gzip=sizes)
pathlib.Path(options.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),"utf8");print(report)

