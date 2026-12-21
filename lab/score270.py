"""Primary endpoint: exact top choice, including correct deferral on unsupported requests."""
from collections import Counter
import json
from math import ceil, comb
from pathlib import Path

LAB = Path(__file__).resolve().parent
LABELS = {"boundary","containment","travel","and","or","other"}


def score(gold, rows):
    if Counter(gold) != Counter({k:18 for k in LABELS}) or [r["id"] for r in rows] != list(range(108)):
        raise ValueError("incomplete or reordered cohort")
    result = {}
    for arm, name in enumerate(("rule","direct","hybrid")):
        labels = [r["labels"][arm] for r in rows]
        if not set(labels) <= LABELS | {"invalid"}:
            raise ValueError("unknown decision")
        good = [i for i,y in enumerate(gold) if labels[i] == y]
        errors = [i for i,y in enumerate(gold) if labels[i] not in (y,"other","invalid")]
        times = sorted(r["ns"][arm] for r in rows)
        if any(type(t) is not int or t <= 0 for t in times):
            raise ValueError("invalid time")
        result[name] = dict(correct=len(good), routed_correct=sum(gold[i]!="other" for i in good),
            wrong=len(errors), deferred=labels.count("other"), invalid=labels.count("invalid"),
            unsupported_routed=[i for i in errors if gold[i]=="other"],
            p95_ms=times[ceil(.95*len(times))-1]/1e6,
            by_class={k:sum(gold[i]==k for i in good) for k in sorted(LABELS)})
        if not arm:
            base = set(good)
            continue
        wins, losses = sorted(set(good)-base), sorted(base-set(good))
        n = len(wins)+len(losses)
        p = min(1,2*sum(comb(n,i) for i in range(min(len(wins),len(losses))+1))/2**n)
        result[name].update(wins=wins, losses=losses, paired_p=p,
            p95_pass= result[name]["p95_ms"] <= 2*result["rule"]["p95_ms"])
    result["transport"] = dict(ok=sum(r["status"]==200 for r in rows),
        input=sum(r["input"] for r in rows),output=sum(r["output"] for r in rows),
        hybrid_used=sum(r["used"] for r in rows), clarify=sum(r["clarify"] for r in rows))
    return result


def replay():
    from lab.trial270 import pins, INPUT
    data = json.loads((LAB/"trial270.json").read_text())
    if pins() != data["freeze"] or pins() != json.loads((LAB/"freeze270.json").read_text()):
        raise ValueError("frozen input mismatch")
    return score([line.split("\t")[0] for line in INPUT.read_text("utf8").splitlines()], data["rows"])


if __name__ == "__main__":
    print(json.dumps(replay()))
