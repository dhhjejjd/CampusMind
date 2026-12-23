"""Compare local rule changes on synthetic examples. Never initiate cloud calls."""
from pathlib import Path
import hashlib
import os
import subprocess
import tempfile
import zipfile
import frozen215

ROOT=Path(__file__).resolve().parents[1]


def run():
    raw=(ROOT/"lab/holdout237.tsv").read_bytes().replace(b"\r\n",b"\n")
    assert hashlib.sha256(raw).hexdigest()=="62737f4898b38e7935a8319437fd293d46722c0fad45c4f9088443974da6235e"
    sets={"development215":[(r["gold"],r["text"]) for r in frozen215.cases()],
          "synthetic237":[tuple(row.split("\t")) for row in raw.decode().splitlines()]}
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(ROOT/"target/ROOT.war") as war:
            for p in war.namelist():
                if p.startswith(("WEB-INF/classes/","WEB-INF/lib/")) and not p.endswith("/"):
                    war.extract(p,tmp)
        cp=os.pathsep.join([".","WEB-INF/classes","WEB-INF/lib/*"])
        source="src/main/java/campus/service/HelpDiagnosis.java"
        for arm in ("batch-218.6","current"):
            body=(ROOT/source).read_bytes() if arm=="current" else subprocess.check_output(
                ["git","show",arm+":"+source],cwd=ROOT)
            Path(tmp,"HelpDiagnosis.java").write_bytes(body)
            subprocess.run(["javac","-proc:none","-encoding","UTF-8","-d",".","-cp",cp,
                            "HelpDiagnosis.java",str(ROOT/"lab/Replay237.java")],cwd=tmp,check=True)
            for label,rows in sets.items():
                data="".join(text+"\n" for _,text in rows)
                answers=subprocess.check_output(["java","-cp",cp,"campus.Replay237"],
                    cwd=tmp,input=data.encode()).decode().splitlines()
                assert len(answers)==len(rows)
                manual=answers.count("other")
                wrong=[i for i,a in enumerate(answers) if a!="other" and a!=rows[i][0]]
                missed=[i for i,a in enumerate(answers) if a=="other" and rows[i][0]!="other"]
                print(arm,label,"correct",len(rows)-manual-len(wrong),"wrong",len(wrong),
                      "manual",manual,"wrong rows",wrong,"missed",len(missed))

if __name__=="__main__":
    run()
