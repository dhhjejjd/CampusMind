"""Offline paired transitions for the frozen 270 receipt. No model calls."""
from collections import defaultdict
import json

from lab.score270 import LABELS, score
from lab.trial270 import INPUT, LAB, pins


def outcome(expected, choice):
    if choice == "invalid":
        return "invalid"
    if choice == "other":
        return "correct_defer" if expected == "other" else "defer"
    return "hit" if expected == choice else "wrong"


def audit(gold, rows):
    for row in rows:
        labels = row.get("labels")
        if (type(row.get("id")) is not int or not isinstance(labels, list)
                or len(labels) != 3 or any(not isinstance(x, str) for x in labels)
                or any(type(row.get(k)) is not bool for k in ("used", "clarify"))):
            raise ValueError("invalid paired evidence")
    original = score(gold, rows)
    groups = {key: defaultdict(list) for key in sorted(LABELS)}
    gained, lost = [], []
    for expected, row in zip(gold, rows, strict=True):
        _, direct, hybrid = row["labels"]
        before, after = outcome(expected, direct), outcome(expected, hybrid)
        groups[expected][f"{before}->{after}"].append(row["id"])
        if (direct == expected) != (hybrid == expected):
            (gained if hybrid == expected else lost).append(row["id"])
    if len(gained) - len(lost) != original["hybrid"]["correct"] - original["direct"]["correct"]:
        raise ValueError("paired totals disagree")
    return dict(gained=gained, lost=lost, by_class=groups,
                callback=[r["id"] for r in rows if r["used"]],
                clarify=[r["id"] for r in rows if r["clarify"]])


def report():
    data = json.loads((LAB / "trial270.json").read_text("utf8"))
    if data["freeze"] != pins() or data["freeze"] != json.loads((LAB / "freeze270.json").read_text("utf8")):
        raise ValueError("frozen input mismatch")
    gold = [line.split("\t")[0] for line in INPUT.read_text("utf8").splitlines()]
    return audit(gold, data["rows"])


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
