"""Benchmark two already-running isolated loopback Tomcats through the shipped Nginx config."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"lab"))
from balancer import POLICIES,render,portable

def main():
    p=argparse.ArgumentParser()
    for flag in ("nginx","k6","out"):p.add_argument("--"+flag,required=True,type=Path)
    p.add_argument("--nodes",nargs=2,type=int,required=True)
    p.add_argument("--vus",type=int,default=6)
    p.add_argument("--seconds",type=int,default=30)
    a=p.parse_args()
    a.out.mkdir(exist_ok=True,parents=True)
    for port in a.nodes:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/board",timeout=5) as r:
            assert "events" in json.load(r)
    for policy in POLICIES:
        with tempfile.TemporaryDirectory(prefix="campus-lb-") as tmp:
            directory=Path(tmp)
            (directory/"logs").mkdir()
            (directory/"temp").mkdir()
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
            conf=portable(render((root/"nginx.conf").read_text(),policy))
            conf=conf.replace("listen 80;",f"listen 127.0.0.1:{port};")
            for n,node in enumerate(a.nodes,1):conf=conf.replace(f"web{n}:8080",f"127.0.0.1:{node}")
            (directory/"nginx.conf").write_text(conf,encoding="utf8")
            cmd=[str(a.nginx.resolve()),"-p",directory.as_posix()+"/","-c","nginx.conf"]
            flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
            subprocess.run(cmd+["-t"],check=True,cwd=directory,creationflags=flags)
            proc=subprocess.Popen(cmd+["-g","daemon off;"],cwd=directory,creationflags=flags)
            base=f"http://127.0.0.1:{port}"
            try:
                for _ in range(40):
                    try:
                        with urllib.request.urlopen(base+"/api/board",timeout=2):break
                    except OSError:time.sleep(.15)
                env=dict(os.environ,BASE=base,POLICY=policy,REPORT=str((a.out/(policy+".json")).resolve()),
                         VUS=str(a.vus),DURATION=f"{a.seconds}s",K6_NO_USAGE_REPORT="true")
                subprocess.run([str(a.k6.resolve()),"run","--quiet",str(root/"lab/k6/gateway.js")],
                               env=env,cwd=root,creationflags=flags,check=True)
            finally:
                subprocess.run(cmd+["-s","quit"],cwd=directory,creationflags=flags)
                proc.wait(timeout=15)

if __name__=="__main__": main()
