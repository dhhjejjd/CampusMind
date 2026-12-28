"""Run the Spring acceptance suite in a fresh disposable two-Tomcat/H2 environment."""
import os
import argparse
import contextlib
import json
import pathlib
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import psutil

ROOT=pathlib.Path(__file__).resolve().parents[1]

def ports(n):
    with contextlib.ExitStack() as stack:
        sockets=[stack.enter_context(socket.socket()) for _ in range(n)]
        for sock in sockets:sock.bind(("127.0.0.1",0))
        return [sock.getsockname()[1] for sock in sockets]

@contextlib.contextmanager
def node(folder,name,args):
    log=folder/(name+".log")
    with log.open("w",encoding="utf8") as stream:
        proc=subprocess.Popen([sys.executable,"-u",str(ROOT/"local_run.py"),*map(str,args)],
                              cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
        try:yield log
        finally:
            if proc.poll() is None:
                children=psutil.Process(proc.pid).children(recursive=True)
                # Stop only descendants of the runner created above.
                for child in reversed(children):
                    try:child.terminate()
                    except psutil.NoSuchProcess:pass
                proc.terminate()
                _,alive=psutil.wait_procs(children,timeout=5)
                for child in alive:
                    try:child.kill()
                    except psutil.NoSuchProcess:pass
                proc.wait(timeout=15)

def ready(url,log):
    until=time.monotonic()+120
    while time.monotonic()<until:
        try:
            with urllib.request.urlopen(url+"/actuator/health",timeout=2) as r:
                if r.status==200:return
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                raise RuntimeError(f"GET /actuator/health denied (HTTP {error.code})") from error
        except OSError:
            pass
        time.sleep(.5)
    raise RuntimeError("Node startup timed out: "+str(log))

def register_student(base,uid,password):
    body=urllib.parse.urlencode({"user":uid,"password":password}).encode()
    request=urllib.request.Request(base+"/api/auth/register",data=body,method="POST",
        headers={"Content-Type":"application/x-www-form-urlencoded"})
    with urllib.request.urlopen(request,timeout=20) as response:
        if response.status!=200:
            raise RuntimeError("temporary persona account registration failed")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--tomcat",type=pathlib.Path,required=True)
    parser.add_argument("--h2",type=pathlib.Path,required=True)
    parser.add_argument("--java",default="java")
    parser.add_argument("--exercise-retrieval",action="store_true",
                        help="start an isolated portable library and verify owner-scoped workflow retrieval")
    parser.add_argument("--workflow-parse-receipt",type=pathlib.Path,
                        help="run the twelve-utterance live parse regression and archive its receipt")
    opts=parser.parse_args()
    if opts.exercise_retrieval:
        os.environ.pop("CAMPUS_AI_URL",None)
        os.environ.pop("IDENTITY_URLS",None)
        os.environ.setdefault("CAMPUS_LIBRARY_PYTHON",sys.executable)
        os.environ["CAMPUS_LIBRARY_HOST"]="127.0.0.1"
        os.environ["CAMPUS_AGENT_KNOWLEDGE_SCOPE"]="policy"
    first,second,rmi,service=ports(4)
    common=["--tomcat",opts.tomcat.resolve(),"--h2",opts.h2.resolve(),"--java",opts.java,
            "--rmi-port",rmi,"--rmi-service-port",service]
    a,b=[f"http://127.0.0.1:{p}" for p in (first,second)]
    with tempfile.TemporaryDirectory() as path:
        root=pathlib.Path(path)
        with node(root,"one",[*common,"--port",first,"--data",root/"first"]) as log:
            ready(a,log)
            match=re.search(r"TCP server running at tcp://[^: ]+:(\d+)",log.read_text("utf8",errors="replace"))
            if not match:raise RuntimeError("Could not identify private H2 port")
            with node(root,"two",[*common,"--second","--shared-h2-port",match[1],"--port",second,"--data",root/"second"]) as secondlog:
                ready(b,secondlog)
                subprocess.run([sys.executable,str(ROOT/"lab/spring_smoke.py"),"--url",a,"--second",b,
                    "--accounts",str(root/"first/private-accounts.json")],check=True)
                persona_password="P-"+__import__("secrets").token_urlsafe(24)
                persona_accounts={f"persona384{letter}":persona_password for letter in "abcdef"}
                for uid,password in persona_accounts.items():
                    register_student(a,uid,password)
                private_accounts=json.loads((root/"first/private-accounts.json").read_text("utf8"))
                private_accounts.update(persona_accounts)
                (root/"first/private-accounts.json").write_text(json.dumps(private_accounts),encoding="utf8")
                if opts.workflow_parse_receipt:
                    subprocess.run([sys.executable,str(ROOT/"competition/daily-ai/persona_sim/run_workflow_parse12.py"),
                        "--url",a,"--accounts",str(root/"first/private-accounts.json"),
                        "--account",next(iter(persona_accounts)),
                        "--output",str(opts.workflow_parse_receipt.resolve()),
                        "--model",os.environ.get("CAMPUS_AGENT_LLM_MODEL","unreported"),
                        "--wire-api",os.environ.get("CAMPUS_AGENT_LLM_WIRE_API","chat")],check=True)
                persona_receipt=pathlib.Path(os.getenv("CAMPUS_PERSONA_RECEIPT",str(root/"persona-receipt.json")))
                subprocess.run([sys.executable,str(ROOT/"competition/daily-ai/persona_sim/run_persona_sim.py"),
                    "--url",a,"--accounts",str(root/"first/private-accounts.json"),
                    "--persona-accounts",",".join(persona_accounts),"--output",str(persona_receipt),
                    *(["--exercise-retrieval"] if opts.exercise_retrieval else [])],check=True)
                subprocess.run([sys.executable,str(ROOT/"competition/daily-ai/persona_sim/verify_receipt.py"),
                    str(persona_receipt)],check=True)
                if os.environ.get("CAMPUS_BROWSER"):
                    env = dict(os.environ, CAMPUS_UI_URL=a, CAMPUS_SECOND_URL=b, CAMPUS_UI_ACCOUNTS=str(root/"first/private-accounts.json"))
                    for script in ("start219", "perf217", "map213", "screen214", "quality218"):
                        subprocess.run(["node", str(ROOT/"lab"/(script+".cjs"))],cwd=ROOT,env=env,check=True)
                    subprocess.run(["node", str(ROOT/"lab/passkey-flow.cjs")], cwd=ROOT, env=env, check=True)
                    subprocess.run(["node", str(ROOT/"lab/workspace-ui.cjs")], cwd=ROOT, env=env, check=True)
                    subprocess.run(["node", str(ROOT/"lab/twin-room-live.cjs")], cwd=ROOT, env=env, check=True)
                    subprocess.run(["node", str(ROOT/"lab/review-flow.cjs")], cwd=ROOT, env=env, check=True)
if __name__=="__main__":main()
