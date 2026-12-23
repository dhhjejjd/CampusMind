"""Frozen synthetic semantic trial. Run at the freeze commit after building the WAR."""
import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

LAB = Path(__file__).resolve().parent
SRC = LAB.parent/"src/main/java/campus"
DATA = LAB/"blind274/cases.jsonl"
PIN = "e95fda483856d0c19d37919be1848cbf32aa20b13f44e7e6711219bc98152d23"
ARMS = ["rule", "enhanced", "direct", "previous", "hybrid"]


def cohort():
    if hashlib.sha256(DATA.read_bytes()).hexdigest() != PIN:
        raise ValueError("cohort changed")
    rows = [json.loads(s) for s in DATA.read_text("utf8").splitlines()]
    return [r for r in rows if r["task"] == "semantic"]


def compile_trial(tmp):
    cp = os.pathsep.join([str(tmp), "target/classes", "target/ROOT/WEB-INF/lib/*",
                          ".runtime/apache-tomcat-10.1.34/lib/servlet-api.jar"])
    legacy = subprocess.check_output(["git","show","bee3952:src/main/java/campus/service/HelpDiagnosis.java"])
    if hashlib.sha256(legacy).hexdigest() != json.loads((LAB/"freeze270.json").read_text())["HelpDiagnosis.java"]:
        raise ValueError("baseline drift")
    (tmp/"Legacy270.java").write_text(legacy.decode().replace("HelpDiagnosis","Legacy270"),encoding="utf8")
    src = (SRC/"HelpDiagnosis.java").read_text("utf8")
    src = src.replace("private static Reply cloud(", "static Reply cloud(")
    src = src.replace("if (response.statusCode()", "Trial274.meter(response); if (response.statusCode()")
    if src.count("Trial274.meter") != 1:
        raise ValueError("transport drift")
    path = tmp/"HelpDiagnosis.java"
    path.write_text(src, encoding="utf8")
    subprocess.run(["javac","-encoding","UTF-8","-proc:none","-cp",cp,"-d",str(tmp),
                    str(path),str(tmp/"Legacy270.java"),str(SRC/"CloudGateway.java"),str(LAB/"Trial274.java")],check=True)
    return cp


def run(cp):
    texts = [r["text"] for r in cohort()]
    if len(texts)!=100 or any("\n" in t or len(t)>240 for t in texts):
        raise ValueError("invalid cohort")
    def shard(indices):
        p=subprocess.run(["java","-Djdk.httpclient.disableRetryConnect=true","-cp",cp,"campus.Trial274"],
                         input="".join(texts[i]+"\n" for i in indices),encoding="utf8",
                         capture_output=True,timeout=1500,check=True)
        return [dict(index=i, **json.loads(line)) for i,line in zip(indices,p.stdout.splitlines(),strict=True)]
    with (LAB/"trial274.json").open("x") as out, ThreadPoolExecutor(2) as pool:
        groups=pool.map(shard,[range(j,100,2) for j in range(2)])
        rows=sorted(sum(groups,[]),key=lambda r:r["index"])
        json.dump(dict(pin=PIN,arms=ARMS,rows=rows),out,indent=2)


if __name__=="__main__":
    with TemporaryDirectory() as d:
        cp=compile_trial(Path(d))
        if sys.argv[1:]==["--paid-100"]:
            run(cp)
