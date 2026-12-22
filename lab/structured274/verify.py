from score import *
import sys


def replay():
    data = []
    diag = Counter()
    for name,group,body in jobs():
        rec=json.loads((OUT/(name+".json")).read_bytes())
        check(rec["request_sha256"]==digest(body))
        for x,p in zip(group,rec["answers"],strict=True):
            a=predict(x,p,"raw")
            b=predict(x,p,"derived") if x["task"]!="safety" else None
            data.append([x["id"],a,b])
    (ROOT/"predictions.jsonl").write_bytes("".join(dumps(x)+"\n" for x in data).encode())


def verify():
    rows=[json.loads(l) for l in (ROOT/"predictions.jsonl").read_bytes().splitlines()]
    check(len(rows)==500)
    results={key:(a,b) for key,a,b in rows}
    check(len(results)==500)
    report=json.loads((ROOT/"report.json").read_bytes())
    summary=defaultdict(lambda:defaultdict(Counter))
    families=defaultdict(lambda:defaultdict(lambda:defaultdict(Counter)))
    diag=Counter()
    usage=Counter()
    for (name,group,body),rec in zip(jobs(),report["batches"],strict=True):
        check(name==rec["batch"] and rec["request_sha256"]==digest(body))
        check(rec["status"]==200 and rec["finish"]=="stop" and "error" not in rec)
        usage.update({k:v for k,v in rec["usage"].items() if type(v) is int})
        for x in group:
            a,b=results.pop(x["id"])
            t=x["task"]
            y=expected(x)
            modes={"raw":a}
            if t!="safety":
                modes["derived"]=b
            if t=="time":
                modes["slots"]=compute(x["slots"],x["travel_min"])
            if t=="context":
                diag["context_"+(",".join(k for k,v in y.items() if a[k]!=v) or "correct")]+=1
            if t=="retrieval":
                diag[f"retrieval_{a==y}_{b==y}"]+=1
                diag["retrieval_disagreements"]+=int(a!=b)
            for mode,z in modes.items():
                for c in [summary[t][mode],families[t][x["family"]][mode]]:
                    c.update(n=1,covered=int(z is not None),unsupported=int(z is None),exact=int(z==y))
    check(not results and usage==report["usage"] and summary==report["summary"] and families==report["families"])
    print(dumps([summary,diag,usage]))


if __name__=="__main__":
    if sys.argv[1:]==["--export-local"]:
        replay()
    verify()
