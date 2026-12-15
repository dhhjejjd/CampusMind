"""Read-only AI isolation probes plus a capacity-one race in an explicitly isolated dual-Tomcat fixture."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import tempfile
import uuid

import httpx
from fastapi.testclient import TestClient

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--node",action="append",required=True)
    p.add_argument("--accounts",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    assert len(a.node)==2
    passwords=json.loads(a.accounts.read_text("utf8"))
    tokens={}
    with httpx.Client(timeout=15,trust_env=False) as client:
        for user in ("club","admin","s001","s002"):
            resp=client.post(a.node[0]+"/api/auth/login",data={"user":user,"password":passwords[user]})
            resp.raise_for_status()
            tokens[user]={"Authorization":"Bearer "+resp.json()["token"]}
        key="IT-"+uuid.uuid4().hex
        res=client.post(a.node[0]+"/api/create?id=1",headers=tokens["club"],data={"title":key,"place":key,"capacity":"1"})
        res.raise_for_status();event=res.json()["id"]
        for action,user in (("submit","club"),("approve","admin")):
            client.post(a.node[1]+"/api/"+action,params={"id":event},headers=tokens[user]).raise_for_status()
        def book(i):
            response=client.post(a.node[i%2]+"/api/join",params={"id":event},headers=tokens[("s001","s002")[i%2]])
            response.raise_for_status()
        with concurrent.futures.ThreadPoolExecutor(8) as pool:list(pool.map(book,range(8)))
        state=client.get(a.node[1]+"/api/state",headers=tokens["admin"]).json()
        row=next(r for r in state["events"] if r["id"]==event)
        assert (row["booked"],row["waiting"])==(1,1)
        checks={"mode":state["mode"],"concurrentRequests":8,"booked":1,"waiting":1}
        with tempfile.TemporaryDirectory() as tmp:
            os.environ.update(DATA_DIR=tmp,FACE_VAULT=tmp,IDENTITY_URL=a.node[0]+"/api/auth/me")
            import sys
            sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ai-service"))
            import app
            with TestClient(app.app) as api:
                outcomes={}
                for name,url,user,status in [
                    ("ownFace","/users/s001/face","s001",200),("foreignFace","/users/s001/face","s002",403),
                    ("foreignDocument","/users/s001/scopes/teaching/documents/"+str(uuid.uuid4()),"s002",403),
                    ("anonymousFace","/users/s001/face",None,401)]:
                    result=api.get(url,headers=tokens[user] if user else {})
                    assert result.status_code==status,(name,result.status_code)
                    outcomes[name]=status
                checks["realSessionChecks"]=outcomes
        a.out.write_text(json.dumps(checks,indent=2),"utf8")
        print(json.dumps(checks))

if __name__=="__main__":main()
