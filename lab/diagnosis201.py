"""Offline paired scoring for the three diagnosis paths. Never reads text or calls a model."""

import argparse
from collections import Counter
import hashlib
import json
from math import ceil, log, sqrt
import os
import re
from statistics import median
import sys

from pilot198 import count, fields, fraction, load, require, wilson


LABELS = ("boundary", "containment", "travel", "and", "or", "other")
BRANCHES = (("boundary", "travel"), ("or", "and"), ("containment", "boundary"),
            ("containment", "travel"))
PATHS = ("manual", "direct", "contrast")
EMPTY = {"status": "NO_DATA", "policy": "SUGGEST_ONLY"}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def identifier(code, prefix, demo):
    pattern = "D[0-9a-f]{32}" if demo else prefix + "[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}"
    require(isinstance(code, str) and re.fullmatch(pattern, code))


def validate(frozen):
    fields(frozen, ("left", "right", "decision"))
    left, right, decision = (frozen[k] for k in ("left", "right", "decision"))
    reviewers = set()
    for sheet in ((left, right) if decision is None else (left, right, decision)):
        fields(sheet, ("edition", "source", "manifest", "authorized", "blind", "reviewer", "labels"))
        require(type(sheet["edition"]) is int and sheet["edition"] == 201)
        require(sheet["source"] in ("HOLDOUT", "SIMULATION") and sheet["source"] == left["source"])
        require(sheet["authorized"] is True and sheet["blind"] is True)
        require(sheet["manifest"] == left["manifest"] and re.fullmatch("[0-9a-f]{64}", sheet["manifest"]))
        demo = sheet["source"] == "SIMULATION"
        identifier(sheet["reviewer"], "R", demo)
        require(sheet["reviewer"] not in reviewers)
        reviewers.add(sheet["reviewer"])
        require(type(sheet["labels"]) is dict and len(sheet["labels"]) <= 20000)
        for key, label in sheet["labels"].items():
            identifier(key, "I", demo)
            require(label in LABELS)
    a, b = left["labels"], right["labels"]
    require(a.keys() == b.keys())
    disputed = {key for key in a if a[key] != b[key]}
    require(bool(disputed) == (decision is not None))
    resolved = decision["labels"] if decision else {}
    require(resolved.keys() == disputed)
    return {**a, **resolved}, disputed


def freeze(frozen, path):
    gold, _ = validate(frozen)
    if not gold:
        return EMPTY
    # Keep the original sheets private. Publish only a commitment through an independent channel.
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as out:
        out.write(canonical(frozen))
    return dict(status="FROZEN", source=frozen["left"]["source"], sha256=digest(frozen))


def decode(row):
    fields(row, ("manual", "manual_ms", "first", "yes", "no", "reply", "mode",
                 "direct_ms", "extra_ms", "calls", "micro_cny"))
    manual, first, reply = row["manual"], row["first"], row["reply"]
    require(manual in LABELS and first in LABELS and reply in ("yes", "no", "skip"))
    require(row["mode"] in ("manual", "rule", "cloud"))
    calls = count(row["calls"], 100)
    cost = row["micro_cny"]
    if cost is not None:
        count(cost, 10**10)
    require(calls or cost == 0)
    require(row["mode"] != "cloud" or calls)
    manual_ms, direct_ms, extra_ms = (count(row[k], 86400000) for k in ("manual_ms", "direct_ms", "extra_ms"))
    if row["mode"] == "manual":
        require(first == "other" and row["yes"] == row["no"] == "" and reply == "skip" and not extra_ms)
    else:
        pair = (row["yes"], row["no"])
        require(pair in BRANCHES and first in pair)
    chosen = "other" if reply == "skip" else row[reply]
    # Direct and contrast share one candidate generation. Never double-bill it.
    return (manual, first, chosen), (manual_ms, direct_ms, direct_ms + extra_ms)


def rate(k, n):
    return dict(**fraction(k, n), ci95=wilson(k, n))


def times(values):
    n = len(values)
    return dict(mean=sum(values) / n, median=median(values) if n >= 10 else None,
                p95=sorted(values)[ceil(.95 * n) - 1] if n >= 100 else None)


def paired(left, right, outcome):
    # One difference per item in [-1,1]. Hoeffding bound, assuming independent items.
    n = len(left)
    delta = (left.count(outcome) - right.count(outcome)) / n
    bound = sqrt(2 * log(40) / n)
    return dict(difference=delta, ci95=[max(-1, delta - bound), min(1, delta + bound)],
                gains=sum(a == outcome and b != outcome for a, b in zip(left, right)),
                losses=sum(a != outcome and b == outcome for a, b in zip(left, right)))


def report(frozen, observed, pin):
    gold, disputed = validate(frozen)
    fields(observed, ("sha256", "closed", "rows"))
    require(observed["sha256"] == pin == digest(frozen) and observed["closed"] is True)
    rows = observed["rows"]
    require(type(rows) is dict and rows.keys() == gold.keys())
    if not gold:
        return EMPTY
    demo = frozen["left"]["source"] == "SIMULATION"
    base = dict(source=frozen["left"]["source"], policy="SUGGEST_ONLY",
                status="SIMULATION" if demo else "DESCRIPTIVE_UNVERIFIED")
    states = {path: [] for path in PATHS}
    durations = {path: [] for path in PATHS}
    cells = Counter()
    for key, label in gold.items():
        row = rows[key]
        answers, elapsed = decode(row)
        outcomes = tuple("abstain" if p == "other" else "correct" if p == label else "wrong" for p in answers)
        cells[(key in disputed, *outcomes, row["micro_cny"] is None, bool(row["calls"]))] += 1
        for path, outcome, ms in zip(PATHS, outcomes, elapsed):
            states[path].append(outcome)
            durations[path].append(ms)
    if not demo and min(cells.values()) < 5:
        return dict(base, status="SUPPRESSED")
    n = len(gold)
    fees = [r["micro_cny"] for r in rows.values()]
    total = None if None in fees else sum(fees)
    shared = dict(calls=sum(r["calls"] for r in rows.values()), unknown_rows=fees.count(None),
                  total_micro_cny=total, per_item_micro_cny=total / n if total is not None else None)
    routes = {}
    for path, results in states.items():
        correct, wrong, skip = (results.count(k) for k in ("correct", "wrong", "abstain"))
        routes[path] = dict(correct=rate(correct, n), wrong=rate(wrong, n), abstain=rate(skip, n),
                            precision=rate(correct, n - skip), time_ms=times(durations[path]),
                            model_cost="none" if path == "manual" else "shared")
    contrasts = {}
    for left, right in (("contrast", "direct"), ("contrast", "manual"), ("direct", "manual")):
        differences = [a - b for a, b in zip(durations[left], durations[right])]
        entry = {k: paired(states[left], states[right], k) for k in ("correct", "wrong", "abstain")}
        entry["extra_ms"] = times(differences)
        entry["extra_micro_cny"] = 0 if right == "direct" else total
        contrasts[left + "_minus_" + right] = entry
    return dict(base, n=n, agreement=rate(n - len(disputed), n), paths=routes, paired=contrasts,
                shared=shared)


def example():
    """Fixed software check. Prefixes cannot be reused on real sheets."""
    labels = {f"D{i:032x}": "boundary" if i < 60 else "travel" for i in range(100)}
    def sheet(i, marks):
        return dict(edition=201, source="SIMULATION", manifest=digest("synthetic-201"), authorized=True,
                    blind=True, reviewer=f"D{i:032x}", labels=marks)
    disputed = dict(list(labels.items())[:10])
    frozen = dict(left=sheet(101, labels), right=sheet(102, {**labels, **dict.fromkeys(disputed, "travel")}),
                  decision=sheet(103, disputed))
    rows = {key: dict(manual="travel", manual_ms=1100, first="boundary", yes="boundary", no="travel",
                      mode="cloud", reply="yes" if i < 70 else "no" if i < 90 else "skip",
                      direct_ms=800, extra_ms=450, calls=1, micro_cny=120)
            for i, key in enumerate(labels)}
    return frozen, dict(sha256=digest(frozen), closed=True, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action")
    create = sub.add_parser("freeze")
    for name in ("left", "right", "out"):
        create.add_argument(name)
    create.add_argument("--decision")
    analyze = sub.add_parser("report")
    analyze.add_argument("frozen", nargs="?")
    analyze.add_argument("observed", nargs="?")
    analyze.add_argument("--pin")
    sub.add_parser("demo")
    args = parser.parse_args()
    try:
        if args.action == "freeze":
            sheets = dict(left=load(args.left), right=load(args.right),
                          decision=load(args.decision) if args.decision else None)
            result = freeze(sheets, args.out)
        elif args.action == "demo":
            data, observed = example()
            result = report(data, observed, digest(data))
        elif args.action == "report" and (args.frozen or args.observed or args.pin):
            require(args.frozen and args.observed and args.pin)
            result = report(load(args.frozen), load(args.observed), args.pin)
        else:
            result = EMPTY
        print(json.dumps(result, allow_nan=False, indent=2))
        return 0
    except (ValueError, TypeError, OSError, RecursionError):
        print("Invalid input, commitment or destination. No report.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
