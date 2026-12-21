"""Privacy-safe descriptive summary for the 261 learning-card review.

The input is deliberately narrow and accepts only synthetic case identifiers.
Review latency is a product signal, not a measurement of paid tutor time or a
learning-effect estimate.  The report therefore stays descriptive until an
authorized pilot supplies a pre-registered denominator.
"""
from collections import defaultdict
import re
import statistics

GROUPS = {"baseline", "card", "campus"}
DECISIONS = {"adopt", "edit", "reject"}
CASE = re.compile(r"^case-[a-z0-9-]{3,40}$")
PRIVATE_KEYS = {"uid", "user", "name", "email", "phone", "student_id", "booking", "booking_id", "raw_text"}


def _number(row, key, integer=False):
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"{key} must be non-negative")
    if integer and int(value) != value:
        raise ValueError(f"{key} must be an integer")
    return value


def validate(rows):
    seen = set()
    clean = []
    allowed = {"case_id", "group", "consent", "review_seconds", "followups",
               "decision", "student_completed", "withdrawn"}
    for row in rows:
        if not isinstance(row, dict) or set(row) - allowed:
            raise ValueError("only approved anonymized fields are accepted")
        case = str(row.get("case_id", ""))
        if not CASE.fullmatch(case) or case in seen:
            raise ValueError("invalid or duplicate synthetic case_id")
        seen.add(case)
        if row.get("group") not in GROUPS or row.get("consent") is not True:
            raise ValueError("group and explicit consent are required")
        if row.get("withdrawn") not in (True, False):
            raise ValueError("withdrawn must be boolean")
        _number(row, "review_seconds")
        _number(row, "followups", integer=True)
        decision = row.get("decision")
        if row["withdrawn"]:
            if decision is not None or row.get("student_completed") not in (None, False):
                raise ValueError("withdrawn case cannot contribute outcomes")
        elif decision not in DECISIONS or not isinstance(row.get("student_completed"), bool):
            raise ValueError("active case needs a decision and completion outcome")
        if set(row) & PRIVATE_KEYS:
            raise ValueError("private identity or booking fields are not accepted")
        clean.append(dict(row))
    return clean


def _percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int((len(ordered) - 1) * fraction)))
    return round(float(ordered[index]), 2)


def summarize(rows):
    clean = validate(rows)
    grouped = defaultdict(list)
    for row in clean:
        grouped[row["group"]].append(row)
    result = {}
    for group in sorted(GROUPS):
        items = grouped[group]
        active = [row for row in items if not row["withdrawn"]]
        seconds = [row["review_seconds"] for row in active]
        result[group] = {
            "denominator": len(items),
            "withdrawn": sum(row["withdrawn"] for row in items),
            "adopted": sum(row.get("decision") == "adopt" for row in active),
            "edited": sum(row.get("decision") == "edit" for row in active),
            "rejected": sum(row.get("decision") == "reject" for row in active),
            "student_completed": sum(row.get("student_completed") is True for row in active),
            "mean_review_seconds": round(statistics.fmean(seconds), 2) if seconds else None,
            "p95_review_seconds": _percentile(seconds, .95),
            "mean_followups": round(statistics.fmean(row["followups"] for row in active), 2) if active else None,
        }
    total = sum(item["denominator"] for item in result.values())
    return {
        "status": "insufficient_sample" if total == 0 or any(item["denominator"] < 3 for item in result.values())
        else "descriptive_only",
        "total": total,
        "groups": result,
        "interpretation": "review latency is a proxy; no tutor-hours or learning-effect claim",
    }


def main():
    import argparse, json
    parser = argparse.ArgumentParser()
    parser.add_argument("input", nargs="?", help="UTF-8 JSON array of anonymized records")
    args = parser.parse_args()
    rows = json.loads(open(args.input, encoding="utf-8").read()) if args.input else []
    print(json.dumps(summarize(rows), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
