"""Offline, exact-match recount. Never calls a model."""
from collections import Counter
import json
from math import ceil
from lab.trial274 import cohort, ARMS, LAB, PIN


def report():
    data=json.loads((LAB/"trial274.json").read_text("utf8"))
    rows=data["rows"]
    gold=[r["gold"]["label"] for r in cohort()]
    if data["pin"]!=PIN or data["arms"]!=ARMS or [r["index"] for r in rows]!=list(range(100)):
        raise ValueError("cohort mismatch")
    if any(len(r["labels"])!=5 or not set(r["labels"])<=set(gold)|{"invalid"}
           or len(r["ns"])!=5 or any(type(t)!=int or t<=0 for t in r["ns"]) for r in rows):
        raise ValueError("malformed trial")
    results={}
    for i,name in enumerate(ARMS):
        pred=[r["labels"][i] for r in rows]
        hits={n for n,(a,b) in enumerate(zip(pred,gold,strict=True)) if a==b}
        wrong=[n for n,(a,b) in enumerate(zip(pred,gold)) if a not in (b,"other","invalid")]
        times=sorted(r["ns"][i] for r in rows)
        p95=times[ceil(.95*len(times))-1]/1e6
        if i==0:
            base=hits
            limit=2*p95
        if name=="previous":
            previous=hits
        results[name]=dict(correct=len(hits),misroutes=len(wrong),errors=wrong,defer=pred.count("other"),
                           invalid=pred.count("invalid"),p95=p95,wins=len(hits-base),losses=sorted(base-hits),
                           speed_pass=p95<=limit)
    results["change"]=dict(gain=sorted(hits-previous),loss=sorted(previous-hits))
    results["meter"]=dict(ok=sum(r["status"]==200 for r in rows),
        input=sum(r["input"] for r in rows),output=sum(r["output"] for r in rows),
        legacy=sum(r["legacyUsed"] for r in rows),calls=sum(r["used"] for r in rows),
        reasons=Counter(r["reason"] for r in rows),clarify=sum(r["clarify"] for r in rows))
    return results


if __name__=="__main__":
    print(json.dumps(report()))
