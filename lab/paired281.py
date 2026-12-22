"""Paired dry run or consented trial. No identities or free text accepted."""
import json
from pathlib import Path
from statistics import median
import sys

TASKS = {"booking","conflict","routing","relocation","recap"}


def compare(records):
    pairs = {}
    for row in records:
        if set(row) != {"pair","task","arm","ms","steps","ok","manual","errors"}:
            raise ValueError("only anonymous counters are allowed")
        if (row["task"] not in TASKS or row["arm"] not in ("manual","agent")
                or any(type(row[k]) is not int or row[k]<0 for k in ("pair","ms","steps","errors"))
                or not row["ms"] or type(row["ok"]) is not bool or type(row["manual"]) is not bool):
            raise ValueError("invalid measurement")
        item=pairs.setdefault((row["task"],row["pair"]),{})
        if row["arm"] in item:
            raise ValueError("duplicate")
        item[row["arm"]]=row
    if not pairs or any(len(item)!=2 for item in pairs.values()):
        raise ValueError("no complete comparison")
    result={}
    for task in sorted(TASKS):
        group=[(item["manual"],item["agent"]) for (name,_),item in pairs.items() if name==task]
        clean=[(a,b) for a,b in group if all(x["ok"] and not x["errors"] for x in (a,b))]
        result[task]=dict(pairs=len(group), joint_clean=len(clean),
            median_ms_saved=median(a["ms"]-b["ms"] for a,b in clean) if clean else None,
            median_steps_saved=median(a["steps"]-b["steps"] for a,b in clean) if clean else None,
            errors=[sum(pair[i]["errors"] for pair in group) for i in (0,1)],
            failures=[sum(not pair[i]["ok"] for pair in group) for i in (0,1)],
            agent_handoffs=sum(b["manual"] for a,b in group))
    return result


if __name__=="__main__":
    print(json.dumps(compare(json.loads(Path(sys.argv[1]).read_text("utf8")))))
