"""Isolated native gateway and broadcast acceptance."""
import base64, concurrent.futures, http.client, json, os, pathlib, socket, sys, time, urllib.parse, uuid
from test_login import token
report={}
def request(port,path="/api/state",source=None,method="GET",data=None,who=None):
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=8,source_address=(source,0) if source else None)
    headers={}
    if who:headers["Authorization"]="Bearer "+token(who)
    if data is not None:headers["Content-Type"]="application/x-www-form-urlencoded"
    try:
        c.request(method,path,urllib.parse.urlencode(data) if data is not None else None,headers)
        r=c.getresponse();body=r.read();assert r.status==200,(r.status,body);return dict(r.getheaders()),json.loads(body)
    finally:c.close()
def ws(port):
    s=socket.create_connection(("127.0.0.1",port),5);s.settimeout(10)
    key=base64.b64encode(os.urandom(16)).decode()
    s.sendall(f"GET /live HTTP/1.1\r\nHost: localhost:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
    head=b""
    while not head.endswith(b"\r\n\r\n"):head+=s.recv(1)
    assert b" 101 " in head,head
    return s,head.decode()
def node(port,ip=None):return request(port,source=ip)[0]["X-Node"]
def check(name,fn):
    try:report[name]={"status":"PASS","data":fn()}
    except Exception as e:report[name]={"status":"FAIL","reason":repr(e)}
def round_robin():
    nodes=[node(18080) for i in range(8)];assert len(set(nodes))==2,nodes;return nodes
def least():
    s,head=ws(18083)
    try:
        upstream=next(line.split(": ",1)[1] for line in head.splitlines() if line.lower().startswith("x-app-instance:"))
        nodes=[node(18083) for _ in range(6)];assert all(n.split("-")[-1]!=upstream.split(":")[-1] for n in nodes),nodes
        return {"held":upstream,"following":nodes}
    finally:s.close()
def ip_hash():
    groups={ip:[node(18084,ip) for _ in range(3)] for ip in ["127.0.0.1","127.0.1.1","127.1.0.1","127.2.3.1"]}
    assert all(len(set(v))==1 for v in groups.values()) and len({v[0] for v in groups.values()})==2,groups;return groups
def broadcast():
    a,_=ws(18081);b,_=ws(18082);run="QA-"+uuid.uuid4().hex
    try:
        request(18080,"/api/create",method="POST",who="club",data=dict(title=run+"-broadcast",place="南教楼",capacity=1))
        messages=[a.recv(512),b.recv(512)];assert all(b"refresh" in m for m in messages),messages
        return {"tomcat-18081":"refresh","tomcat-18082":"refresh"}
    finally:
        a.close();b.close();request(18080,"/api/cleanup",method="POST",who="admin",data=dict(run=run))
for name,fn in [("round_robin",round_robin),("least_conn",least),("ip_hash",ip_hash),("fanout",broadcast)]:check(name,fn)
pathlib.Path(sys.argv[1]).write_text(json.dumps(report,indent=2,ensure_ascii=False),"utf8")
print(json.dumps(report,ensure_ascii=False));sys.exit(any(v["status"]=="FAIL" for v in report.values()))

