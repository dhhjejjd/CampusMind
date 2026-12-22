"""Offline comparison of the original predictions and the weekday repair."""
from collections import Counter, defaultdict
from replay import ROOT, OUT, check, batches, infer, json, predict, expected, sys


def export():
    records=[]
    predictions=[]
    locked=json.loads((OUT/"locked.json").read_bytes())
    for name,group,body in batches():
        rec=json.loads((OUT/(name+".json")).read_bytes())
        check(locked[name]==rec["request_sha256"]==infer.digest(body))
        answers=rec.pop("answers",[None]*10)
        records.append(dict(batch=name,**rec))
        for x,p in zip(group,answers,strict=True):
            item=[x["id"]]
            for mode in ["raw","derived"]:
                try:
                    item.append(predict(x,p,mode))
                except (ValueError,TypeError,IndexError,KeyError,AttributeError):
                    item.append(None)
            predictions.append(item)
    (ROOT/"predictions.jsonl").write_bytes("".join(infer.dumps(p)+"\n" for p in predictions).encode())
    return records


def read(path):
    return [json.loads(l) for l in path.read_bytes().splitlines()]


def compute(records):
    old={i:a for i,a,_ in read(ROOT.parent/"predictions.jsonl")}
    rows=read(ROOT/"predictions.jsonl")
    check(len(rows)==100)
    new={i:(a,b) for i,a,b in rows}
    usage=Counter()
    total=Counter()
    families=defaultdict(Counter)
    for rec,(name,group,body) in zip(records,batches(),strict=True):
        check(rec["batch"]==name and rec["request_sha256"]==infer.digest(body))
        check(rec["model"]==infer.MODEL and rec["status"]==200 and rec["finish"]=="stop")
        usage.update({k:v for k,v in rec["usage"].items() if type(v) is int})
        for x in group:
            y=expected(x)
            a,b=new.pop(x["id"])
            first=old[x["id"]]==y
            for c in (total,families[x["family"]]):
                c.update(n=1,original=int(first),covered=int(a is not None),unsupported=int(a is None),
                         repaired=int(a==y),last_step=int(b==y),gained=int(not first and a==y),
                         lost=int(first and a!=y),still_wrong=int(not first and a!=y))
                for k,v in y.items():
                    c[k+"_errors"]+=int(a is None or a[k]!=v)
    check(not new and total["original"]==18 and total["n"]==100)
    return dict(summary=total,usage=usage,families=families,batches=records)


if __name__=="__main__":
    path=ROOT/"report.json"
    if sys.argv[1:]==["--export-local"]:
        path.write_bytes((json.dumps(compute(export()),ensure_ascii=False,indent=2)+"\n").encode())
    report=json.loads(path.read_bytes())
    check(compute(report["batches"])==report)
    print(report["summary"],report["usage"])
