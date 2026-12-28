"""Pre-registered scoring and exact paired tests for benchmark-v3. No network."""
from __future__ import annotations

from decimal import Decimal
import json
import math
import re
import unicodedata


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
            or any(type(value) not in (str, int, float) for value in answers)
            or any(type(ref) is not int or not 1 <= ref <= len(selected) for ref in refs)
            or len(set(refs)) != len(refs)):
        return "bad-schema"
    if target["kind"] == "abstain":
        return "correct" if not answers and not refs else "failed-refusal"
    if not answers and not refs:
        return "refused"
    if len(answers) != len(target["values"]) or any(
            norm(value) not in {norm(option) for option in options.split("|")}
            for value, options in zip(answers, target["values"])):
        return "wrong-values"
    if {selected[ref - 1] for ref in refs} != set(target["refs"]):
        return "wrong-evidence"
    return "correct"


def mcnemar(pairs):
    """Exact two-sided McNemar test on (reference_correct, candidate_correct)."""
    wins = sum(not reference and candidate for reference, candidate in pairs)
    losses = sum(reference and not candidate for reference, candidate in pairs)
    trials = wins + losses
    tail = sum(math.comb(trials, k) for k in range(min(wins, losses) + 1))
    probability = min(1.0, (2 * tail) / (2 ** trials))
    return {
        "candidateWins": wins,
        "referenceWins": losses,
        "pTwoSided": probability,
        "significantAdvantage": wins > losses and probability < 0.05,
    }


def latency(rows):
    values = sorted(row["ms"] + row["retrievalUs"] / 1000 for row in rows)
    return {
        f"p{percent}Ms": round(values[math.ceil(len(values) * percent / 100) - 1], 3)
        for percent in (50, 95)
    }
