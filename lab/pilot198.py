"""Offline analysis for PILOT192. No network, names, raw answers or participant-level output."""
import argparse
from collections import Counter
import json
from math import ceil, hypot, sqrt
from pathlib import Path
import re
from statistics import median, NormalDist
import sys

TASKS = ("T1", "L1")
ARMS = ("self", "peer")
GATES = ("authorized", "consented", "frozen", "randomized", "followup_closed")
RISKS = ("disclosure", "duplicate_booking", "over_capacity")
HIDDEN = "已抑制"
SIM = "模拟数据 · 仅演练，不代表真人或教学效果"
REAL = "待复核的匿名输入 · 工具不核实招募、授权或教学效果"
Z = NormalDist().inv_cdf(.975)


def require(ok):
    if not ok:
        raise ValueError("输入不符合试点白名单或计数不一致")


def fields(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys))


def count(n, maximum=10_000_000):
    require(type(n) is int and 0 <= n <= maximum)
    return n


def template():
    return dict(edition=198, source="SIMULATION", gates=dict.fromkeys(GATES, 0),
                incidents=dict.fromkeys(RISKS, 0), unlinked=0,
                groups={t: {a: dict(assigned=0, withdrawn=0) for a in ARMS} for t in TASKS},
                people=[], review=None)


def _pairs(pairs):
    require(len(pairs) == len(dict(pairs)))
    return dict(pairs)


def load(path):
    with Path(path).open("rb") as f:
        data = f.read(16_000_001)
    require(len(data) <= 16_000_000)
    return json.loads(data.decode("utf-8-sig"), object_pairs_hook=_pairs,
                      parse_constant=lambda _: require(False))


def wilson(k, n):
    if not n:
        return None
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    half = Z * sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return [max(0., c - half), min(1., c + half)]


def contrast(peer, control):
    """Newcombe independent proportions, Wilson score limits without continuity correction."""
    k, n = peer
    h, m = control
    if not n or not m:
        return None
    x, y = k / n, h / m
    xl, xu = wilson(k, n)
    yl, yu = wilson(h, m)
    d = x - y
    return dict(difference=d, ci95=[d - hypot(x - xl, yu - y), d + hypot(xu - x, y - yl)])


def fraction(k, n):
    return dict(numerator=k, denominator=n, rate=k / n if n else None)


def assessment(test):
    if test is None:
        return "absent"
    fields(test, ("form", "done", "right", "hint", "retry"))
    require(count(test["form"], 9999) > 0)
    done = count(test["done"], 2)
    right = count(test["right"], done)
    hint = count(test["hint"], 1)
    require(count(test["retry"], 100) == 0 or done > 0)
    if done < 2:
        return "partial"
    return "pass" if right == 2 and not hint else "other_complete"


def validate(person, source, sessions):
    fields(person, ("id", "task", "arm", "pre", "immediate", "day", "delay_s", "help",
                    "session", "wait_s", "timeout", "learning_s", "coord_s", "extra_help",
                    "deviation", "checked_in", "self_report", "request_withdrawn"))
    simulated = source == "SIMULATION"
    suffix = "[a-f0-9]{32}" if simulated else "[a-f0-9]{12}4[a-f0-9]{3}[89ab][a-f0-9]{15}"
    require(isinstance(person["id"], str) and re.fullmatch(("D" if simulated else "P") + suffix, person["id"]))
    task, arm = person["task"], person["arm"]
    require(task in TASKS and arm in ARMS)
    count(person["pre"], 2)
    for name in ("timeout", "extra_help", "deviation", "checked_in", "request_withdrawn"):
        count(person[name], 1)
    if person["self_report"] is not None:
        count(person["self_report"], 1)
    learn = count(person["learning_s"], 86400)
    count(person["coord_s"], 86400)
    wait = person["wait_s"]
    if wait is not None:
        count(wait, learn)
    help_code, session = person["help"], person["session"]
    require(help_code in ("none", "declined", "unmatched", "completed", "interrupted"))
    require(arm == "peer" or help_code == "none")
    require((session is not None) == (help_code in ("completed", "interrupted")))
    deviation = bool(person["deviation"] or learn > 1200)
    if session is not None:
        fields(session, ("id", "teach_s", "prep_s", "coord_s"))
        sid = session["id"]
        require(isinstance(sid, str) and re.fullmatch(("M" if simulated else "S") + suffix, sid))
        require(wait is not None)
        require(0 < count(session["teach_s"], 86400))
        count(session["prep_s"], 86400)
        identity = (task, arm, session["teach_s"], session["prep_s"], count(session["coord_s"], 86400))
        require(sessions.setdefault(sid, identity) == identity)
        deviation |= session["teach_s"] > 900 or wait + session["teach_s"] > learn
    immediate = assessment(person["immediate"])
    day = assessment(person["day"])
    delay = person["delay_s"]
    if day == "absent":
        require(delay is None)
    else:
        if not 72000 <= count(delay, 31 * 86400) < 100800:
            day = "outside_window"
            deviation = True
        if immediate != "absent":
            require(person["immediate"]["form"] != person["day"]["form"])
    markers = dict(checked_in=person["checked_in"], self_report_yes=person["self_report"] == 1,
                   self_report_missing=person["self_report"] is None, timeout=person["timeout"],
                   no_response=wait is None, declined=help_code == "declined", unmatched=help_code == "unmatched",
                   help_completed=help_code == "completed", help_interrupted=help_code == "interrupted",
                   request_withdrawn=person["request_withdrawn"], extra_help=person["extra_help"], deviation=deviation)
    for phase in ("immediate", "day"):
        test = person[phase] or {}
        markers[phase + "_hint"] = bool(test.get("hint"))
        markers[phase + "_retry"] = bool(test.get("retry"))
    return immediate, day, markers


def safe_partition(groups):
    return all(n >= 5 for n in groups.values() if n)


def details(rows, withdrawn):
    counts = Counter()
    waits, meetings = [], {}
    coord = 0
    for person, (initial, day, markers) in rows:
        counts.update(markers)
        counts["initial_" + initial] += 1
        counts["day_" + day] += 1
        if person["wait_s"] is not None:
            waits.append(person["wait_s"])
        coord += person["coord_s"]
        session = person["session"]
        if session is not None:
            meetings[session["id"]] = session
    waits.sort()
    n = len(rows) + withdrawn
    passed = counts["day_pass"]
    complete = passed + counts["day_other_complete"]
    missing = n - complete
    teaching = sum(s["teach_s"] for s in meetings.values())
    # No disjoint small cells from combining released indicators. Do not publish rare session counts.
    flags = {k: counts[k] for k in rows[0][1][2]}
    states = ("pass", "other_complete", "partial", "absent")
    result = dict(observed=len(rows), withdrawn=withdrawn, flags=flags,
                  immediate={s: counts["initial_" + s] for s in states},
                  day={s: counts["day_" + s] for s in states + ("outside_window",)},
                  completers=fraction(passed, complete), no_return=fraction(counts["day_absent"], n),
                  missing_range=[passed / n, (passed + missing) / n],
                  responders=len(waits), median_wait_s=median(waits) if len(waits) >= 10 else HIDDEN if waits else None,
                  p95_wait_s=waits[ceil(.95 * len(waits)) - 1] if len(waits) >= 100 else HIDDEN if waits else None,
                  individual_coordination_minutes=coord / 60)
    if 0 < len(meetings) < 5:
        result["cost"] = HIDDEN
    else:
        helped = counts["help_completed"]
        result["cost"] = dict(sessions=len(meetings), teaching_minutes=teaching / 60,
                              preparation_minutes=sum(s["prep_s"] for s in meetings.values()) / 60,
                              total_coordination_minutes=(coord + sum(s["coord_s"] for s in meetings.values())) / 60,
                              minutes_per_completed_help=teaching / 60 / helped if helped else None)
    return result


def review_summary(review):
    if review is None:
        return None
    fields(review, ("blind_reviewers", "tp", "fp", "fn", "tn"))
    require(count(review["blind_reviewers"], 2) == 2)
    cells = {k: count(review[k]) for k in ("tp", "fp", "fn", "tn")}
    if sum(cells.values()) < 5 or not safe_partition(cells):
        return HIDDEN
    k, n = cells["tp"], cells["tp"] + cells["fp"]
    return dict(counts=cells, precision=fraction(k, n), ci95=wilson(k, n), action="仅供人工复核")


def analyze(data):
    fields(data, template())
    require(type(data["edition"]) is int and data["edition"] == 198)
    require(data["source"] in ("SIMULATION", "TRIAL"))
    report = dict(label=SIM if data["source"] == "SIMULATION" else REAL)
    fields(data["incidents"], RISKS)
    if sum(count(x) for x in data["incidents"].values()):
        return dict(report, status="STOP", action="立即停用关联流程，通知负责人，复核修复后再开放")
    fields(data["gates"], GATES)
    gates = sum(count(x, 1) for x in data["gates"].values())
    lost = data["unlinked"]
    if lost is not None:
        count(lost)
    fields(data["groups"], TASKS)
    buckets = {(t, a): [] for t in TASKS for a in ARMS}
    ids, sessions = set(), {}
    require(type(data["people"]) is list)
    for person in data["people"]:
        checked = validate(person, data["source"], sessions)
        require(person["id"] not in ids)
        ids.add(person["id"])
        buckets[person["task"], person["arm"]].append((person, checked))
    for t in TASKS:
        fields(data["groups"][t], ARMS)
        for a in ARMS:
            group = data["groups"][t][a]
            fields(group, ("assigned", "withdrawn"))
            require(count(group["assigned"]) == len(buckets[t, a]) + count(group["withdrawn"]))
    review = review_summary(data["review"])
    if not ids:
        return dict(report, status="NO_DATA")
    if gates != len(GATES):
        return dict(report, status="NOT_READY")
    report.update(status="RETAINED_ONLY" if lost != 0 else "DESCRIPTIVE",
                  unlinked=lost if lost is None or lost == 0 or lost >= 5 else HIDDEN,
                  tasks={}, review=review)
    for t in TASKS:
        counts, ranges, groups = {}, {}, {}
        release, detail = True, True
        for arm in ARMS:
            rows = buckets[t, arm]
            group = data["groups"][t][arm]
            n, withdrawn = group["assigned"], group["withdrawn"]
            passed = sum(day == "pass" for _, (_, day, _) in rows)
            counts[arm] = (passed, n)
            # Suppress both arms and their contrast together. No marginal totals or arbitrary filters.
            release &= passed >= 5 and n - passed >= 5
            patterns = Counter((i, d, tuple(m.values())) for _, (i, d, m) in rows)
            detail &= len(rows) >= 5 and safe_partition(patterns) and (not withdrawn or withdrawn >= 5)
            groups[arm] = dict(pass_rate=fraction(passed, n))
            if n and lost is not None:
                # Each arm may contain up to all unlinked withdrawals. This envelope is conservative.
                extra = max(4, lost) if lost else 0  # Never infer a suppressed small count from the bounds.
                ranges[arm] = [passed / (n + extra), (passed + extra) / (n + extra)]
        if not release:
            report["tasks"][t] = HIDDEN
            continue
        entry = dict(groups=groups, peer_minus_self=contrast(counts["peer"], counts["self"]) if lost == 0 else None)
        if lost:
            entry["unlinked_bounds"] = [ranges["peer"][0] - ranges["self"][1],
                                         ranges["peer"][1] - ranges["self"][0]]
        elif lost is None:
            entry["unlinked_bounds"] = [-1., 1.]
        for arm in ARMS:
            groups[arm]["details"] = details(buckets[t, arm], data["groups"][t][arm]["withdrawn"]) if detail else HIDDEN
        report["tasks"][t] = entry
    return report


def demo():
    """Synthetic fixed inputs only. Prefixes prevent relabelling this example as a trial."""
    data = template()
    data["gates"] = dict.fromkeys(GATES, 1)
    data["review"] = dict(blind_reviewers=2, tp=90, fp=10, fn=5, tn=95)
    for task in TASKS:
        for arm in ARMS:
            data["groups"][task][arm] = dict(assigned=125, withdrawn=5)
            for i in range(120):
                number = len(data["people"])
                helped = arm == "peer" and i < 60
                threshold = 60 + (10 if (arm == "peer") == (task == "T1") else 0)
                day = None if i >= 110 else dict(form=2, done=1 if i >= 100 else 2,
                    right=2 if i < threshold else 1, hint=int(80 <= i < 90), retry=int(90 <= i < 100))
                data["people"].append(dict(id=f"D{number:032x}", task=task, arm=arm, pre=i % 3,
                    immediate=dict(form=1, done=2, right=2, hint=0, retry=0),
                    day=day, delay_s=86400 if day else None, learning_s=1200, coord_s=10,
                    wait_s=(60 if arm == "self" else 150) + i if i < 110 else None, timeout=int(i >= 110),
                    help="none" if arm == "self" else "completed" if helped else "declined" if i < 90 else "unmatched",
                    session=dict(id=f"M{number//2:032x}", teach_s=900, prep_s=120, coord_s=60) if helped else None,
                    extra_help=0, deviation=0, checked_in=int(helped), self_report=int(i < 80), request_withdrawn=0))
    return data


def self_check():
    report = analyze(demo())
    require(report["label"] == SIM and report["status"] == "DESCRIPTIVE")
    for task, sign in (("T1", 1), ("L1", -1)):
        row = report["tasks"][task]
        require(abs(row["peer_minus_self"]["difference"] - sign * .08) < 1e-12)
        require(row["groups"]["peer"]["details"]["cost"]["minutes_per_completed_help"] == 7.5)
    return dict(label=SIM, status="SELF_CHECK_OK")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("template").add_argument("path")
    commands.add_parser("report").add_argument("path")
    commands.add_parser("demo")
    commands.add_parser("self-check")
    opts = parser.parse_args()
    try:
        if opts.command == "template":
            with Path(opts.path).open("x", encoding="utf-8") as f:
                json.dump(template(), f, indent=2)
            return 0
        result = analyze(load(opts.path)) if opts.command == "report" else analyze(demo()) if opts.command == "demo" else self_check()
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return 2 if result["status"] == "STOP" else 0
    except (ValueError, TypeError, OSError, RecursionError):
        print("输入无效或无法读写，未生成分析。请检查白名单、计数、编码与目标文件。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
