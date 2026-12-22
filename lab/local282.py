"""Development only. Reuse prior classification where a network call would be required."""
import subprocess, os, json
from tempfile import TemporaryDirectory
from lab.trial274 import LAB,SRC,cohort

with TemporaryDirectory() as tmp:
    cp=os.pathsep.join([tmp,"target/classes","target/ROOT/WEB-INF/lib/*",
                        ".runtime/apache-tomcat-10.1.34/lib/servlet-api.jar"])
    subprocess.run(["javac","-proc:none","-encoding","UTF-8","-cp",cp,"-d",tmp,
                    str(LAB/"Local282.java"),str(SRC/"HelpDiagnosis.java")],check=True)
    test=cohort()
    data=json.loads((LAB/"trial274.json").read_text())["rows"]
    out=subprocess.run(["java","-cp",cp,"campus.Local282"],input="".join(r["text"]+"\n" for r in test),
                       encoding="utf8",capture_output=True,check=True).stdout.splitlines()
    change=[]
    correct=wrong=0
    for i,(r,v,pick) in enumerate(zip(test,data,out,strict=True)):
        old=v["labels"][-1]
        y=r["gold"]["label"]
        if pick=="reuse":
            if not v["used"]:
                raise ValueError("prior cloud decision unavailable")
            pick=old
        if old!=pick:
            change.append([i,old,pick,y])
        correct+=pick==y
        wrong+=pick not in ("other",y)
    print(dict(correct=correct,wrong=wrong,change=change))
