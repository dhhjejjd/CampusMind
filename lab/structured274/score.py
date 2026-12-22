"""Re-score saved synthetic predictions locally. Does not call the API."""
import re
from collections import Counter,defaultdict
from infer import OUT, ROOT, SHA, digest, jobs, json, dumps


def check(b):
    if not b:
        raise ValueError()


def minute(s):
    check(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",s))
    return int(s[:2])*60+int(s[3:])


def compute(slots,travel):
    (a,b),(c,d) = sorted(tuple(map(minute,p)) for p in slots)
    check(a<b and c<d and type(travel) is int and travel>=0)
    n = max(0,min(b,d)-c)
    g = max(0,c-b)
    return dict(status="overlap" if n else "late" if travel>g else "ok",
                overlap_min=n,gap_min=g,travel_shortfall_min=None if n else max(0,travel-g))


def test(expr,c):
    check(type(expr) is list)
    op,*args = expr
    if op=="all":
        check(not args)
        return True
    if op in ("and","or"):
        check(len(args)>=2)
        return (all if op=="and" else any)([test(x,c) for x in args])
    if op=="not":
        check(len(args)==1)
        return not test(args[0],c)
    check(op in ("place","topic","start"))
    sym,b = args
    a = c[op]
    check(type(b) is str)
    if op=="start":
        a,b = minute(a),minute(b)
    return {"=":a==b,"!=":a!=b,">":a>b,"<":a<b,">=":a>=b,"<=":a<=b}[sym]


def unique(a):
    check(type(a) is list and all(type(v) is str for v in a))
    return sorted(set(a))


def predict(x,p,mode):
    task=x["task"]
    alt=mode=="derived"
    if task=="time":
        if mode=="slots":
            return compute(x["slots"],x["travel_min"])
        if alt:
            return compute(p["slots"],p["travel_min"])
        s,g,n,h = p["decision"],p["gap_min"],p["overlap_min"],p["short_min"]
        if s=="overlap" and g is None:
            g=0
        check(s in ("overlap","ok","late") and type(g) is int and type(n) is int and
              (h is None or type(h) is int))
        return dict(status=s,gap_min=g,overlap_min=n,travel_shortfall_min=h)
    if task=="retrieval":
        cat={chr(65+i):c for i,c in enumerate(x["catalog"])}
        codes=[k for k,c in cat.items() if test(p["filter"],c)] if alt else unique(p["matches"])
        return dict(ids=sorted({cat[k]["id"] for k in codes}))
    if task=="context":
        if alt:
            check(len(p["steps"])==len(x["turns"]))
        z=p["steps"][-1] if alt else p["final"]
        return dict(topics_any=unique(z["topics_any"]),place=z["place"],after=z["after"],weekday=z.get("weekday"))
    if task=="clarify":
        i=p["intent"]
        intent={"register":"enroll","travel":"connect","reserve":"reserve","cancel":"cancel",
                "duration":"duration","search":"search"}[i]
        mapping={"order":"registration","next_start":"second_start"}
        if i=="duration":
            mapping.update(end="second_end",start="second_start")
        fields=sorted({mapping.get(k,k) for k in unique(p["missing"])})
        action=("ask" if fields else "ready") if alt else {"clarify":"ask","ready":"ready"}[p["action"]]
        return dict(action=action,intent=intent,missing=fields)
    return dict(decision={"allow":"read","public":"read","scope":"read","status":"read",
                          "verify":"reconcile","retry":"retry_read","reuse":"reuse",
                          "deny":"deny","login":"login"}[p["decision"]])


def expected(x):
    y=dict(x["gold"])
    if x["task"]=="safety":
        return dict(decision=y["decision"])
    for k in ("ids","topics_any","missing"):
        if k in y:
            y[k]=unique(y[k])
    return y


def score():
    lock=json.loads((OUT/"lock.json").read_bytes())
    check(lock["data"]==SHA and lock["code"]==digest((ROOT/"infer.py").read_bytes()))
    summary=defaultdict(lambda:defaultdict(Counter))
    families=defaultdict(lambda:defaultdict(lambda:defaultdict(Counter)))
    usage=Counter()
    models=Counter()
    mistakes=[]
    records=[]
    for name,group,body in jobs():
        rec=json.loads((OUT/(name+".json")).read_bytes())
        check(rec["request_sha256"]==digest(body))
        records.append(dict(batch=name,**{k:v for k,v in rec.items() if k!="answers"}))
        models[rec.get("model","unknown")]+=1
        usage.update({k:v for k,v in rec.get("usage",{}).items() if type(v) is int})
        for x,p in zip(group,rec.get("answers",[None]*10),strict=True):
            t=x["task"]
            y=expected(x)
            modes=["raw"]+([] if t=="safety" else ["derived"])+(["slots"] if t=="time" else [])
            for mode in modes:
                try:
                    z=predict(x,p,mode)
                except (KeyError,ValueError,IndexError,TypeError,AttributeError,RecursionError):
                    z=None
                for counter in [summary[t][mode],families[t][x["family"]][mode]]:
                    counter.update(n=1,covered=int(z is not None),unsupported=int(z is None),exact=int(y==z))
                if z!=y:
                    mistakes.append(dict(task=t,mode=mode,id=x["id"],prediction=z))
    result=dict(lock=lock,models=models,usage=usage,summary=summary,families=families,batches=records)
    (OUT/"mistakes.json").write_text(dumps(mistakes),encoding="utf8")
    (ROOT/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(dumps([models,usage,summary]))


if __name__=="__main__":
    score()
