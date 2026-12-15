"""Private, offline, two-stage protocol. All inputs are local. No invitations or service writes."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
import os
import re
import secrets
from statistics import NormalDist, median
import sys

if __package__:
    from . import pilot198 as p
else:
    import pilot198 as p

require, fields, count = p.require, p.fields, p.count
NO_DATA = {"status": "NO_DATA"}
STOP = {"status": "STOP", "action": "立即停用相关流程并通知负责人"}


def templates():
    assumptions = dict(baseline_bp=0, lift_bp=0, retention_bp=0, design_bp=10000)
    def intake(**extra):
        return dict(authorized=False, isolated=False, consented=False, closed=False,
                    incidents=dict.fromkeys(p.RISKS, 0), people=[], **extra)
    return dict(plan=dict(edition=204, source="TRIAL", protocol=None,
                          family_alpha_bp=500, power_bp=8000,
                          tasks={k: assumptions.copy() for k in p.TASKS}),
                pretest=intake(withdrawn=0), roster=intake(),
                trial=dict(p.template(), source="TRIAL"))


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(data):
    return hashlib.sha256(encode(data)).hexdigest()


def store(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as output:
        output.write(encode(data))
    return digest(data)


def power(plan):
    fields(plan, templates()["plan"])
    require(type(plan["edition"]) is int and plan["edition"] == 204)
    require(plan["source"] in ("TRIAL", "SIMULATION"))
    alpha = count(plan["family_alpha_bp"], 500) / 10000
    target = count(plan["power_bp"], 9999) / 10000
    require(alpha > 0 and target >= .8)
    fields(plan["tasks"], p.TASKS)
    # Two prespecified, two-sided comparisons. Dilute both rates before planning for ITT.
    z = NormalDist().inv_cdf(1 - alpha / (2 * len(p.TASKS)))
    beta = NormalDist().inv_cdf(target)
    result = {}
    for task in p.TASKS:
        assumptions = plan["tasks"][task]
        fields(assumptions, ("baseline_bp", "lift_bp", "retention_bp", "design_bp"))
        baseline, lift, retained = [count(assumptions[k], 10000) / 10000
                                    for k in ("baseline_bp", "lift_bp", "retention_bp")]
        design = count(assumptions["design_bp"], 100000) / 10000
        require(baseline > 0 and lift > 0 and baseline + lift < 1 and retained > 0 and design >= 1)
        x, y = retained * baseline, retained * (baseline + lift)
        pooled = (x + y) / 2
        score = z * math.sqrt(2 * pooled * (1 - pooled)) + beta * math.sqrt(x * (1 - x) + y * (1 - y))
        n = max(10, math.ceil(design * (score / (y - x)) ** 2))
        result[task] = dict(per_arm=n, itt_self=x, itt_peer=y,
                            sparse_expected=min(x, 1-y) * n / design < 5)
    return dict(status="PLANNING_ONLY", alpha_each=alpha / len(p.TASKS), power_each=target,
                tasks=result, total=2 * sum(r["per_arm"] for r in result.values()))


def validate_plan(plan):
    result = power(plan)
    require(isinstance(plan["protocol"], str) and re.fullmatch("[0-9a-f]{64}", plan["protocol"]))
    require(len(set(plan["protocol"])) > 1)
    require(not any(row["sparse_expected"] for row in result["tasks"].values()))
    require(result["total"] <= 12000)  # One closed 198-format file. Never trim observations to fit.
    return result


def label(plan):
    return p.SIM if plan["source"] == "SIMULATION" else p.REAL


def identify(key, plan):
    pattern = r"D[0-9a-f]{32}" if plan["source"] == "SIMULATION" else r"P[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}"
    require(isinstance(key, str) and re.fullmatch(pattern, key))


def incident(data):
    fields(data["incidents"], p.RISKS)
    return any(count(v) for v in data["incidents"].values())


def ready(data, kind):
    fields(data, templates()[kind])
    if incident(data):
        return STOP
    if not all(data[k] is True for k in ("authorized", "isolated", "consented", "closed")):
        return NO_DATA
    require(isinstance(data["people"], list))
    if not data["people"]:
        return NO_DATA


def pretest(plan, data):
    rejected = ready(data, "pretest")
    if rejected:
        return rejected
    n = len(data["people"]) + count(data["withdrawn"], 20)
    if not 12 <= n <= 20:
        return dict(status="SIZE_REVIEW", label=label(plan))
    pairs, ids = Counter(), set()
    timings = defaultdict(list)
    for person in data["people"]:
        fields(person, ("id", "runs"))
        identify(person["id"], plan)
        require(person["id"] not in ids)
        ids.add(person["id"])
        require(type(person["runs"]) is list and len(person["runs"]) == 2)
        results = []
        for task, run in zip(p.TASKS, person["runs"]):
            fields(run, ("task", "done", "assisted", "steps", "seconds"))
            require(run["task"] == task)
            done, assisted = count(run["done"], 1), count(run["assisted"], 1)
            steps, seconds = count(run["steps"], 9999), count(run["seconds"], 86400)
            require(not done or (steps and seconds))
            results.append(bool(done and not assisted))
            timings[task].append((steps, seconds))
        pairs[tuple(results)] += 1
    counts = [sum(v for flags, v in pairs.items() if flags[j]) for j in range(2)]
    passed = min(counts) * 100 >= 85 * n
    # The operational gate is private even when counts are withheld.
    result = dict(status="PRETEST_READY" if passed else "REVISE", label=label(plan), usability=p.HIDDEN)
    if ((not data["withdrawn"] or data["withdrawn"] >= 5) and p.safe_partition(pairs)
            and all(k >= 5 and n-k >= 5 for k in counts)):
        result["usability"] = {}
        for task, k in zip(p.TASKS, counts):
            durations = timings[task]
            result["usability"][task] = dict(independent=p.fraction(k, n), ci95=p.wilson(k, n),
                median_steps=median(x for x, _ in durations) if len(durations) >= 10 else None,
                median_seconds=median(s for _, s in durations) if len(durations) >= 10 else None)
    return result


def seat(person):
    return digest([person[k] for k in ("id", "task", "arm", "pre")])


def assign(plan, pilot, roster, output):
    target = validate_plan(plan)
    if incident(roster) or incident(pilot):
        return STOP
    check = pretest(plan, pilot)
    if check["status"] != "PRETEST_READY":
        return check
    invalid = ready(roster, "roster")
    if invalid:
        return invalid
    used = {r["id"] for r in pilot["people"]}
    grouped = {task: defaultdict(list) for task in p.TASKS}
    for person in roster["people"]:
        fields(person, ("id", "pre", "task"))
        identify(person["id"], plan)
        require(person["id"] not in used and person["task"] in p.TASKS)
        used.add(person["id"])
        grouped[person["task"]][count(person["pre"], 2)].append(person)
    rng = secrets.SystemRandom()
    assignments = []
    for task, groups in grouped.items():
        if sum(map(len, groups.values())) != 2 * target["tasks"][task]["per_arm"]:
            return dict(status="SIZE_REVIEW", label=label(plan))
        # Even total implies an even number of odd strata. Randomly choose which receive the extra self seat.
        odd = [pre for pre in groups if len(groups[pre]) % 2]
        rng.shuffle(odd)
        for pre, people in groups.items():
            rng.shuffle(people)
            cut = len(people) // 2 + (pre in odd[:len(odd)//2])
            for i, person in enumerate(people):
                assignments.append(dict(person, arm="self" if i < cut else "peer"))
    rng.shuffle(assignments)
    private = dict(plan=digest(plan), pilot=digest(pilot), roster=digest(roster), seats=assignments)
    return dict(status="ALLOCATED", label=label(plan), sha256=store(output, private))


def report(plan, draw, trial):
    if incident(trial):
        return STOP
    fields(trial, p.template())
    fields(trial["gates"], p.GATES)
    if not trial["people"] or not all(count(n, 1) for n in trial["gates"].values()):
        return NO_DATA
    target = validate_plan(plan)
    fields(draw, ("plan", "pilot", "roster", "seats"))
    require(draw["plan"] == digest(plan) and trial["source"] == plan["source"])
    seats, ids, strata = set(), set(), Counter()
    for person in draw["seats"]:
        fields(person, ("id", "task", "arm", "pre"))
        identify(person["id"], plan)
        require(person["id"] not in ids and person["task"] in p.TASKS and person["arm"] in p.ARMS)
        ids.add(person["id"])
        seats.add(seat(person))
        strata[person["task"], count(person["pre"], 2), person["arm"]] += 1
    for row in trial["people"]:
        require(seat(row) in seats)
    unlinked = 0
    for task in p.TASKS:
        for score in range(3):
            require(abs(strata[task, score, "self"] - strata[task, score, "peer"]) <= 1)
        n = target["tasks"][task]["per_arm"]
        for arm in p.ARMS:
            require(sum(strata[task, score, arm] for score in range(3)) == n)
            unlinked += n - count(trial["groups"][task][arm]["assigned"], n)
    require(trial["unlinked"] is None or trial["unlinked"] == unlinked)
    # Preserve 198's original denominators, suppression, missing-data bounds and non-causal labelling.
    return p.analyze(trial)


def pinned(path, pin):
    data = p.load(path)
    require(digest(data) == pin)
    return data


def command(args):
    if not args.action:
        return NO_DATA
    if args.action == "template":
        return templates()[args.kind]
    if args.action == "power":
        return power(p.load(args.plan))
    if args.action == "freeze":
        plan = p.load(args.plan)
        assumptions = validate_plan(plan)
        return dict(status="FROZEN", label=label(plan), sha256=store(args.out, plan), power=assumptions)
    plan = pinned(args.plan, args.pin)
    validate_plan(plan)
    if args.action == "pretest":
        data = p.load(args.pilot)
        result = pretest(plan, data)
        if result["status"] == "PRETEST_READY":
            result["sha256"] = digest(data)
        return result
    if args.action == "assign":
        return assign(plan, pinned(args.pilot, args.pilot_pin), p.load(args.roster), args.out)
    return report(plan, pinned(args.draw, args.draw_pin), pinned(args.trial, args.trial_pin))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("template").add_argument("kind", choices=templates())
    for action, names in (("power", ""), ("freeze", "out"), ("pretest", "pilot"),
                          ("assign", "pilot roster out"), ("report", "draw trial")):
        op = sub.add_parser(action)
        op.add_argument("plan")
        for name in names.split():
            op.add_argument(name)
        if action not in ("power", "freeze"):
            op.add_argument("--pin", required=True)
        if action == "assign":
            op.add_argument("--pilot-pin", required=True)
        if action == "report":
            op.add_argument("--draw-pin", required=True)
            op.add_argument("--trial-pin", required=True)
    try:
        result = command(parser.parse_args())
        print(json.dumps(result, allow_nan=False, ensure_ascii=False, indent=2))
        return 2 if result.get("status") == "STOP" else 0
    except (ValueError, KeyError, TypeError, OSError, RecursionError, OverflowError):
        print("输入、授权或冻结摘要不匹配，未输出明细。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    sys.exit(main())
