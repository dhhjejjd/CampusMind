"""Pre-registered exact-match scoring on cited answers. No network."""
import json
import math
import re
import unicodedata
from decimal import Decimal


def norm(value):
    text = unicodedata.normalize("NFKC", str(value)).strip()
    if re.fullmatch(r"-?\d{1,10}(?:\.\d{1,6})?", text):
        return Decimal(text)
    return text


def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError("duplicate key")
    return dict(items)


def judge(raw, selected, target):
    try:
        data = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, TypeError):
        return "bad-json"
    if not isinstance(data, dict) or set(data) != {"values", "refs"}:
        return "bad-schema"
    answers, refs = data["values"], data["refs"]
    if (not isinstance(answers, list) or not isinstance(refs, list)
            or any(type(v) not in (str, int, float) for v in answers)
            or any(type(r) is not int or not 1 <= r <= len(selected) for r in refs)
            or len(set(refs)) != len(refs)):
        return "bad-schema"
    if target["kind"] == "abstain":
        return "correct" if not answers and not refs else "failed-refusal"
    if not answers and not refs:
        return "refused"
    if len(answers) != len(target["values"]) or any(
        norm(val) not in {norm(x) for x in options.split("|")}
        for val, options in zip(answers, target["values"])
    ):
        return "wrong-values"
    if {selected[i - 1] for i in refs} != set(target["refs"]):
        return "wrong-evidence"
    return "correct"


def mcnemar(pairs):
    wins = sum(not a and b for a, b in pairs)
    losses = sum(a and not b for a, b in pairs)
    n = wins + losses
    tail = sum(math.comb(n, k) for k in range(min(wins, losses) + 1))
    p = min(1, (2 * tail) / (2 ** n))
    return dict(graphWins=wins, graphLosses=losses, pTwoSided=p, significantAdvantage=wins > losses and p < .05)


def latency(rows):
    times = sorted(row["ms"] + row["retrievalUs"] / 1000 for row in rows)
    return {f"p{p}Ms": round(times[math.ceil(len(times) * p / 100) - 1], 3) for p in (50, 95)}
