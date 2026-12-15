"""Exercise deployed model backends. Use a dedicated consenting test account, never production samples."""
import argparse
import json
import os
from pathlib import Path
import time
import uuid

import httpx

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",required=True)
    p.add_argument("--user",required=True)
    p.add_argument("--dify",action="store_true")
    p.add_argument("--face-fixtures",type=Path,help="Dedicated opt-in samples: enroll.jpg, live.jpg, replay.jpg")
    args=p.parse_args()
    with httpx.Client(base_url=args.base,timeout=160,follow_redirects=False) as client:
        login=client.post("/api/auth/login",data={"user":args.user,"password":os.environ["CAMPUS_TEST_PASSWORD"]})
        login.raise_for_status()
        client.headers["Authorization"]="Bearer "+login.json()["token"]
        root="/ai/users/"+args.user
        scope=root+"/scopes/acceptance"
        ident=str(uuid.uuid4())
        path=scope+"/documents/"+ident
        def wait(state):
            deadline=time.monotonic()+300
            while time.monotonic()<deadline:
                response=client.get(path);response.raise_for_status()
                current=response.json()["state"]
                if current==state:return
                if current=="failed":raise RuntimeError("worker marked generation failed")
                time.sleep(2)
            raise TimeoutError(state)
        def ask(mode,workflow=False):
            result=client.post(scope+"/ask",json={"question":"星桥社维护哪个场馆？","mode":mode,"workflow":workflow})
            result.raise_for_status()
            sources=result.json()["sources"]
            assert any(s["document"]==ident and s["location"] for s in sources)
            assert "实验馆" in result.json()["answer"]
        def write(name):
            result=client.put(path,params={"format":"md"},content=("# 星桥社\n星桥社维护"+name+"实验馆。").encode())
            result.raise_for_status()
            wait("ready")
        try:
            write("甲")
            for mode in ("rag","local","global","hybrid"):ask(mode)
            graph=client.get(scope+"/graph",params={"q":"星桥社"})
            graph.raise_for_status()
            assert graph.json()["edges"] and graph.json()["communities"]
            if args.dify:ask("hybrid",True)
            write("乙")
            result=client.post(scope+"/ask",json={"question":"星桥社维护哪个场馆？"})
            result.raise_for_status()
            assert any(s["version"]==2 and "乙实验馆" in s["text"] for s in result.json()["sources"])
        finally:
            client.delete(path).raise_for_status()
            wait("deleted")
        response=client.get(scope+"/graph")
        response.raise_for_status()
        assert all(x["doc"]!=ident for x in response.json()["edges"]+response.json()["communities"])
        print("PASS model-backed document revisions, citations, graph and deletion")
        if args.face_fixtures:
            face=root+"/face"
            assert client.get(face).json()=={"enrolled":False},"dedicated empty account required"
            def sample(name):return (args.face_fixtures/(name+".jpg")).read_bytes()
            client.post(face+"/enroll",content=sample("enroll"),headers={"X-Consent":"face-enrollment-v1"}).raise_for_status()
            try:
                live=client.post(face+"/verify",content=sample("live"))
                live.raise_for_status();assert live.json()["matched"]
                assert client.post(face+"/verify",content=sample("replay")).status_code==422
            finally:client.delete(face).raise_for_status()
            print("PASS supplied live/replay capture pair; no biometric content emitted")

if __name__=="__main__":main()
