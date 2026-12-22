"""Offline evidence audit. Synthetic precision is not a user satisfaction or safety measure."""
from collections import Counter
from pathlib import Path
import json
from lab.trial274 import LAB, cohort
from lab.score274 import report


def risk(rows, targets):
    # Fit a Laplace-smoothed estimate only on the previous development cohort.
    train=json.loads((LAB/"trial270.json").read_text())["rows"]
    labels=[s.split("\t")[0] for s in (LAB/"independent270.tsv").read_text("utf8").splitlines()]
    groups=Counter()
    hits=Counter()
    for old,y in zip(train,labels,strict=True):
        rule,_,decision=old["labels"]
        if decision=="other":
            continue
        group=(decision,rule==decision)
        groups[group]+=1
        hits[group]+=int(decision==y)
    assessed=[]
    for row,y in zip(rows,targets,strict=True):
        rule,_,_,_,decision=row["labels"]
        if decision=="other":
            continue
        key=(decision,rule==decision)
        assessed.append(((hits[key]+1)/(groups[key]+2),int(decision==y)))
    curve=[]
    for threshold in (0,.6,.8,.9,.95):
        accepted=[hit for p,hit in assessed if p>=threshold]
        curve.append(dict(threshold=threshold,accepted=len(accepted),wrong=accepted.count(0)))
    return dict(curve=curve, brier=sum((p-hit)**2 for p,hit in assessed)/len(assessed) if assessed else None)


def audit():
    result=report()
    data=json.loads((LAB/"trial274.json").read_text())["rows"]
    gold=[x["gold"]["label"] for x in cohort()]
    if not all(x["status"]==200 and x["input"]>0 and x["output"]>0 for x in data):
        raise ValueError("missing usage")
    usage=[result["meter"]["input"],result["meter"]["output"]]
    for path in ("structured274","structured274/context_fix"):
        bill=json.loads((LAB/path/"report.json").read_text("utf8"))["usage"]
        usage[0]+=bill["prompt_tokens"]
        usage[1]+=bill["completion_tokens"]
    groups=Counter()
    for x,y in zip(data,gold,strict=True):
        for key,label in zip(("rule","enhanced","direct","previous","hybrid"),x["labels"],strict=True):
            groups[key]+=int(label==y)
    if any(v!=result[k]["correct"] for k,v in groups.items()):
        raise ValueError("independent count mismatch")
    return dict(usage=usage,peak_cny=(9*usage[0]+27*usage[1])/1e6,diagnostic=risk(data,gold),
                matches=groups,approved=False)


if __name__=="__main__":
    print(json.dumps(audit()))
