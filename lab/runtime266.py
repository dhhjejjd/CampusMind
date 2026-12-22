"""Validate a production-like evidence manifest without inventing measurements."""
from collections import Counter
import math
ALLOWED={"measured","pending","skipped"}
def validate(manifest):
    if not isinstance(manifest,dict) or not manifest.get("environment") or not manifest.get("commit"):
        raise ValueError("environment and commit are required")
    metrics=manifest.get("metrics")
    if not isinstance(metrics,list): raise ValueError("metrics must be a list")
    seen=set(); out=[]
    for item in metrics:
        if not isinstance(item,dict) or not item.get("name") or item["name"] in seen: raise ValueError("metric name must be unique")
        seen.add(item["name"]); state=item.get("state")
        if state not in ALLOWED: raise ValueError("metric state is invalid")
        if state=="measured":
            value=item.get("value")
            source=item.get("source")
            if (type(value) not in (int,float) or isinstance(value,bool)
                    or not math.isfinite(value) or value < 0
                    or not isinstance(source,str) or not source.strip()):
                raise ValueError("measured metric needs a finite nonnegative value and source")
        if state=="pending" and item.get("value") is not None: raise ValueError("pending metric cannot contain a value")
        out.append({"name":item["name"],"state":state,"source":item.get("source")})
    counts=Counter(i["state"] for i in out)
    return {"commit":manifest["commit"],"environment":manifest["environment"],"metrics":out,"counts":dict(counts),"status":"ready_for_review" if counts.get("pending",0)==0 else "pending_evidence"}
