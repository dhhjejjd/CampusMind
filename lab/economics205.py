"""Private, closed-term service accounting. No direct identifiers, external connections or sales estimates."""
import argparse
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import re
import sys

if __package__:
    from . import pilot198 as p
else:
    import pilot198 as p

require, fields, count = p.require, p.fields, p.count
WORK = ("teaching", "organizing", "support", "volunteer")
EXPENSE = ("equipment", "model", "other")
GATES = ("authorized", "consented", "deduplicated", "closed", "checked")
RISKS = ("disclosure", "duplicate_charge", "duplicate_booking", "over_capacity")
REASONS = ("access", "effort", "resolution", "budget", "privacy", "reliability", "training", "other")
NO_DATA = {"status": "NO_DATA"}


def period():
    return dict(valid=0, cells=[], work={k: dict(minutes=None, allocated_micro_cny=None) for k in WORK},
                expenses={k: None for k in EXPENSE}, model_calls=None)


def template():
    return dict(edition=205, source="INSTITUTION", term=None, scope=None, ledger=None,
                gates=dict.fromkeys(GATES, False), incidents=dict.fromkeys(RISKS, 0),
                trial=period(), reference=None, feedback=None)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=True, allow_nan=False,
                                     separators=(",", ":")).encode("ascii")).hexdigest()


def proof(value, simulation):
    prefix = "D" if simulation else "E"
    require(isinstance(value, str) and re.fullmatch(prefix + "[0-9a-f]{64}", value)
            and len(set(value[1:])) > 1)


def ratio(amount, base, multiplier=1):
    if amount is None or not base:
        return None
    return float((Decimal(amount) * multiplier / base).quantize(Decimal(".000001"), rounding=ROUND_HALF_UP))


def add(values):
    total = 0
    for amount in values:
        if amount is None:
            return None
        total += amount
    return total


def metric(n, total):
    return dict(numerator=n, denominator=total, rate=ratio(n, total))


def parse_period(data):
    fields(data, period())
    n = count(data["valid"])
    cells = data["cells"]
    require(type(cells) is list)
    seen, results, followup, access = set(), Counter(), Counter(), Counter()
    visible = True
    for row in cells:
        fields(row, ("result", "followup", "access", "n"))
        r, f, a = key = row["result"], row["followup"], row["access"]
        require(r in ("completed", "declined", "interrupted", "unserved"))
        require(f in ("not_invited", "no_response", "returned"))
        require(a in ("not_tested", "independent", "assisted", "incomplete"))
        require(key not in seen)
        seen.add(key)
        size = count(row["n"], n)
        require(size > 0)
        visible &= size >= 5
        results[r] += size
        followup[f] += size
        access[a] += size
    require(sum(results.values()) == n)
    fields(data["work"], WORK)
    minutes, costs = {}, {}
    for name, row in data["work"].items():
        fields(row, ("minutes", "allocated_micro_cny"))
        duration = minutes[name] = row["minutes"]
        fee = costs[name] = row["allocated_micro_cny"]
        if duration is not None:
            count(duration, 10**9)
        if fee is not None:
            count(fee, 10**15)
        require(duration != 0 or fee in (None, 0))
    fields(data["expenses"], EXPENSE)
    for name, charge in data["expenses"].items():
        if charge is not None:
            count(charge, 10**15)
        costs[name] = charge
    calls = data["model_calls"]
    if calls is not None:
        count(calls, 10**10)
        require(calls or costs["model"] in (None, 0))
    if not n:
        return None
    completed = results["completed"]
    # Suppress the whole joint table if a small cell or an invariant outcome can identify a subgroup.
    if not visible or (completed and n - completed < 5):
        return p.HIDDEN
    total = add(costs.values())
    paid = add(costs[name] for name in costs if name != "volunteer")
    return dict(valid=n, completion=metric(completed, n),
                completed_per_100=ratio(completed, n, 100),
                followup=metric(followup["returned"], n - followup["not_invited"]),
                accessible_independent=metric(access["independent"], n - access["not_tested"]),
                work_minutes=minutes,
                minutes_per_100={name: ratio(value, n, 100) for name, value in minutes.items()},
                model_calls=calls, costs_micro_cny=costs,
                excluding_volunteer_micro_cny=paid,
                total_micro_cny=total, cny_per_100=ratio(total, n*10000),
                cny_per_completed=ratio(total, completed*1000000),
                missing_costs=[name for name in WORK + EXPENSE if costs[name] is None])


def feedback(row, simulation, proofs):
    if row is None:
        return dict(intent="NOT_RECORDED")
    fields(row, ("authorized", "evidence", "intent", "reasons"))
    require(row["authorized"] is True)
    proof(row["evidence"], simulation)
    require(row["evidence"] not in proofs)
    require(row["intent"] in ("continue", "conditional", "decline", "undecided"))
    reasons = row["reasons"]
    require(type(reasons) is list and len(reasons) <= len(REASONS)
            and all(reason in REASONS for reason in reasons) and len(set(reasons)) == len(reasons))
    return dict(intent=row["intent"], reasons=sorted(reasons))


def analyze(data):
    fields(data, template())
    require(type(data["edition"]) is int and data["edition"] == 205)
    require(data["source"] in ("INSTITUTION", "SIMULATION"))
    sim = data["source"] == "SIMULATION"
    fields(data["incidents"], RISKS)
    if sum(count(value) for value in data["incidents"].values()):
        return dict(status="STOP", action="暂停相关流程，通知负责人并独立对账")
    fields(data["gates"], GATES)
    if not all(value is True for value in data["gates"].values()):
        return NO_DATA
    trial = parse_period(data["trial"])
    if trial is None:
        return NO_DATA
    require(isinstance(data["term"], str) and re.fullmatch(r"20[0-9]{2}-(spring|autumn)", data["term"]))
    proofs = data["scope"], data["ledger"]
    for value in proofs:
        proof(value, sim)
    require(proofs[0] != proofs[1])
    intent = feedback(data["feedback"], sim, proofs)
    reference = data["reference"]
    old = None
    if reference is not None:
        fields(reference, ("comparable", "period"))
        require(reference["comparable"] is True)
        old = parse_period(reference["period"])
        require(old is not None)
    if p.HIDDEN in (trial, old):
        return dict(status="SUPPRESSED", source=data["source"])
    delta = None
    if old is not None:
        def difference(a, b):
            return round(a-b, 6) if a is not None and b is not None else None
        delta = {k: difference(trial[k], old[k]) for k in ("completed_per_100", "cny_per_100", "cny_per_completed")}
        delta["minutes_per_100"] = {key: difference(trial["minutes_per_100"][key], old["minutes_per_100"][key])
                                    for key in WORK}
    return dict(status="SIMULATION" if sim else "DESCRIPTIVE_UNVERIFIED", source=data["source"],
                term=data["term"], trial=trial, reference=old, trial_minus_reference=delta, feedback=intent)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("template")
    sub.add_parser("digest").add_argument("path")
    report = sub.add_parser("report")
    report.add_argument("path")
    report.add_argument("--pin", required=True)
    args = parser.parse_args()
    try:
        if args.action == "template":
            result = template()
        elif args.action is None:
            result = NO_DATA
        else:
            data = p.load(args.path)
            pin = digest(data)
            if args.action == "report":
                require(args.pin == pin)
            result = analyze(data)
            if args.action == "digest" and result["status"] in ("SIMULATION", "DESCRIPTIVE_UNVERIFIED"):
                result = dict(status="REVIEW_REQUIRED", source=data["source"], sha256=pin)
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
        return 2 if result.get("status") == "STOP" else 0
    except (ValueError, TypeError, KeyError, OSError, RecursionError):
        print("输入、凭证摘要或核算口径不一致，未生成报告。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    sys.exit(main())
