"""Use the pinned production classifier in a temporary JVM. Paid run is explicit."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor

LAB = Path(__file__).resolve().parent
SRC = LAB.parent / "src/main/java/campus"
INPUT = LAB / "independent270.tsv"
FILES = [INPUT, SRC/"HelpDiagnosis.java", SRC/"CloudGateway.java", LAB/"Trial270.java", Path(__file__), LAB/"score270.py"]


def pins():
    return {p.name: hashlib.sha256(p.read_text("utf8").encode()).hexdigest() for p in FILES}


def compile_trial(tmp):
    cp = os.pathsep.join([str(tmp), "target/classes", "target/ROOT/WEB-INF/lib/*",
                          ".runtime/apache-tomcat-10.1.34/lib/servlet-api.jar"])
    src = (SRC/"HelpDiagnosis.java").read_text("utf8")
    src = src.replace("private static Reply cloud(", "static Reply cloud(")
    src = src.replace("if (response.statusCode()", "Trial270.meter(response); if (response.statusCode()")
    if src.count("Trial270.meter") != 1:
        raise ValueError("transport drift")
    path = tmp/"HelpDiagnosis.java"
    path.write_text(src, encoding="utf8")
    subprocess.run(["javac", "-encoding", "UTF-8", "-proc:none", "-cp", cp, "-d", str(tmp),
                    str(path), str(SRC/"CloudGateway.java"), str(LAB/"Trial270.java")], check=True)
    return cp


def run(cp):
    if pins() != json.loads((LAB/"freeze270.json").read_text()):
        raise ValueError("freeze mismatch")
    texts = [line.split("\t")[1] for line in INPUT.read_text("utf8").splitlines()]
    if len(set(texts)) != len(texts) or len(texts) != 108 or max(map(len,texts)) > 150:
        raise ValueError("invalid cohort")
    def shard(indices):
        p = subprocess.run(["java", "-Djdk.httpclient.disableRetryConnect=true", "-cp", cp, "campus.Trial270"],
                           input="".join(texts[i]+"\n" for i in indices), encoding="utf8",
                           capture_output=True, timeout=1200, check=True)
        return [dict(id=i, **json.loads(line)) for i,line in zip(indices,p.stdout.splitlines(),strict=True)]
    with (LAB/"trial270.json").open("x") as out, ThreadPoolExecutor(2) as pool:
        groups = pool.map(shard, [range(j,108,2) for j in range(2)])
        rows = sorted(sum(groups, []), key=lambda r:r["id"])
        json.dump(dict(freeze=pins(), rows=rows), out, indent=2)


if __name__ == "__main__":
    with TemporaryDirectory() as d:
        cp = compile_trial(Path(d))
        if sys.argv[1:] == ["--paid-108"]:
            run(cp)
