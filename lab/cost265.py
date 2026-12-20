"""Privacy-safe cost/adoption ledger for an authorized pilot."""
import re
from collections import defaultdict
CASE = re.compile(r"^case-[a-z0-9-]{3,40}$")
GROUPS = {"baseline", "assistant", "campus"}

def validate(rows):
    seen=set(); clean=[]
    for row in rows:
        case=str(row.get("case_id",""))
        if not CASE.fullmatch(case) or case in seen: raise ValueError("invalid case_id")
        seen.add(case)
        if row.get("group") not in GROUPS: raise ValueError("invalid group")
        for key in ("coordination_seconds","model_calls","cloud_cost_cents"):
            value=row.get(key)
            if not isinstance(value,(int,float)) or value<0: raise ValueError("invalid cost field")
        if row.get("human_fallback") not in (True,False) or row.get("resolved") not in (True,False): raise ValueError("invalid outcome")
        clean.append(dict(row))
    return clean

def summarize(rows):
    clean=validate(rows); groups=defaultdict(list)
    for row in clean: groups[row["group"]].append(row)
    out={}
    for group in sorted(GROUPS):
        items=groups[group]; resolved=sum(r["resolved"] for r in items)
        total=sum(float(r["cloud_cost_cents"])+float(r["coordination_seconds"])/60 for r in items)
        out[group]={"cases":len(items),"resolved":resolved,"human_fallback":sum(r["human_fallback"] for r in items),"model_calls":sum(r["model_calls"] for r in items),"total_cost_units":round(total,2),"cost_per_resolved":round(total/resolved,2) if resolved else None}
    return {"status":"insufficient_sample" if not clean or any(v["cases"]<3 for v in out.values()) else "descriptive_only","groups":out}
