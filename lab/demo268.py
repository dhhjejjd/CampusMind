"""Validate a transparent competition demo checklist."""
SCENARIOS={"change-time","cancel-venue","reject-sync","offline","cloud-off","device-recovery"}
def validate(rows):
    seen=set(); out=[]
    for row in rows:
        name=row.get("scenario"); state=row.get("state")
        if name not in SCENARIOS or name in seen: raise ValueError("scenario must be unique and known")
        if state not in {"verified","pending","blocked"}: raise ValueError("invalid state")
        for key in ("expected","fallback","evidence"):
            if not isinstance(row.get(key),str) or not row[key].strip(): raise ValueError("evidence fields are required")
        seen.add(name); out.append({"scenario":name,"state":state,"evidence":row["evidence"]})
    return {"total":len(out),"verified":sum(r["state"]=="verified" for r in out),"pending":sum(r["state"]=="pending" for r in out),"blocked":sum(r["state"]=="blocked" for r in out),"rows":out,"status":"ready" if out and all(r["state"]=="verified" for r in out) else "not_ready"}
