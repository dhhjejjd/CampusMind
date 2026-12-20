"""Privacy-safe pilot evidence validator and summary.

This module accepts only synthetic case identifiers. It never contacts users or services.
"""
from collections import Counter, defaultdict
import re

GROUPS = {"baseline", "assistant", "campus"}
CASE = re.compile(r"^case-[a-z0-9-]{3,40}$")


def validate(rows):
    seen = set()
    clean = []
    for row in rows:
        case = str(row.get("case_id", ""))
        if not CASE.fullmatch(case) or case in seen:
            raise ValueError("invalid or duplicate synthetic case_id")
        seen.add(case)
        if row.get("group") not in GROUPS or row.get("consent") is not True:
            raise ValueError("group and explicit consent are required")
        if row.get("withdrawn") not in (True, False):
            raise ValueError("withdrawn must be boolean")
        if row.get("withdrawn") and any(row.get(k) for k in ("completed", "followup_completed")):
            raise ValueError("withdrawn case cannot contribute outcomes")
        seconds = row.get("time_seconds")
        if not isinstance(seconds, (int, float)) or seconds < 0:
            raise ValueError("time_seconds must be non-negative")
        if not isinstance(row.get("completed"), bool) or not isinstance(row.get("followup_completed"), bool):
            raise ValueError("outcomes must be boolean")
        if not row.get("completed") and not str(row.get("unresolved_reason", "")).strip():
            raise ValueError("incomplete case needs unresolved_reason")
        clean.append(dict(row))
    return clean


def summarize(rows):
    clean = validate(rows)
    grouped = defaultdict(list)
    for row in clean:
        grouped[row["group"]].append(row)
    result = {}
    for group in sorted(GROUPS):
        items = grouped[group]
        active = [r for r in items if not r["withdrawn"]]
        unresolved = Counter(str(r.get("unresolved_reason", "")).strip() for r in active if not r["completed"])
        result[group] = {
            "denominator": len(items),
            "withdrawn": sum(r["withdrawn"] for r in items),
            "completed": sum(r["completed"] for r in active),
            "followup_completed": sum(r["followup_completed"] for r in active),
            "mean_time_seconds": round(sum(r["time_seconds"] for r in active) / len(active), 2) if active else None,
            "unresolved_reasons": dict(sorted(unresolved.items())),
        }
    observed = sum(v["denominator"] for v in result.values())
    return {"status": "insufficient_sample" if observed == 0 or any(v["denominator"] < 3 for v in result.values()) else "descriptive_only",
            "total": observed, "groups": result}
