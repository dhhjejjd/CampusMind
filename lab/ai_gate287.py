"""Offline, paired, three-arm semantic routing evaluation. No provider calls."""
import argparse
import hashlib
import json
from math import ceil
from pathlib import Path
import unicodedata

LAB = Path(__file__).resolve().parent
CORPUS = LAB / "blind274/cases.jsonl"
PIN = "e95fda483856d0c19d37919be1848cbf32aa20b13f44e7e6711219bc98152d23"
RECEIPT = "e8d962b608badca73f55f1d9018f0f79bc02d972a5d23816ba51e218dbf4202a"
ARMS = ("rules", "ai", "hybrid")
LABELS = {"boundary", "containment", "travel", "and", "or", "other"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_fields(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "duplicate JSON key")
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique_fields)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def question(text):
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def cases(path, pin, *, previous=()):
    raw = path.read_bytes()
    require(digest(raw) == pin, "frozen corpus hash mismatch")
    rows = [parse(line) for line in raw.decode("utf8").splitlines()]
    if pin == PIN:
        rows = [row for row in rows if row["task"] == "semantic"]
    require(len(rows) == 100, "expected exactly 100 semantic questions")
    ids, texts, labels = set(), {question(r["text"]) for r in previous}, set()
    for i, row in enumerate(rows):
        require(isinstance(row, dict) and row.get("task") == "semantic", f"invalid task {i}")
        uid, text, gold = row.get("id"), row.get("text"), row.get("gold")
        require(isinstance(uid, str) and uid.strip() and uid not in ids, f"duplicate or invalid id {i}")
        require(isinstance(text, str) and question(text) and question(text) not in texts,
                f"duplicate, known or empty question {i}")
        require(isinstance(gold, dict) and isinstance(gold.get("label"), str)
                and gold["label"] in LABELS, f"invalid gold {i}")
        ids.add(uid)
        texts.add(question(text))
        labels.add(gold["label"])
    require(labels == LABELS, "incomplete class coverage")
    return rows


def score(data, gold, pin):
    require(isinstance(data, dict) and set(data) == {"corpus", "rows"}
            and data["corpus"] == pin, "response corpus mismatch")
    rows = data["rows"]
    require(type(rows) is list and len(rows) == len(gold) == 100, "response count mismatch")
    for i, (row, case) in enumerate(zip(rows, gold, strict=True)):
        require(isinstance(row, dict) and set(row) == {"id", "textHash", "ns", *ARMS}
                and row["id"] == case["id"] and row["textHash"] == digest(case["text"].encode()),
                f"missing, reordered or mismatched input {i}")
        require(isinstance(row["ns"], dict) and set(row["ns"]) == set(ARMS), f"missing timing {i}")
        for arm in ARMS:
            require(type(row[arm]) is str and row[arm] in LABELS, f"invalid {arm} label {i}")
            require(type(row["ns"][arm]) is int and 0 < row["ns"][arm] < 2**63,
                    f"invalid {arm} latency {i}")
    results = {}
    baseline = set()
    for arm in ARMS:
        hits, wrong = set(), []
        for i, (row, case) in enumerate(zip(rows, gold, strict=True)):
            if row[arm] == case["gold"]["label"]:
                hits.add(i)
            elif row[arm] != "other":
                wrong.append(i)
        if arm == "rules":
            baseline = hits
        durations = sorted(row["ns"][arm] for row in rows)
        p95 = durations[ceil(.95 * len(rows)) - 1]
        manual = sum(row[arm] == "other" for row in rows)
        metrics = dict(correct=len(hits), accuracy=len(hits)/100, misroutes=len(wrong),
                       misroute_rate=len(wrong)/100, manual=manual, coverage=(100-manual)/100,
                       p50_ns=durations[49], p95_ns=p95, wrong_indices=wrong,
                       wins=sorted(hits-baseline), losses=sorted(baseline-hits))
        if arm != "rules":
            checks = dict(accuracy=len(hits) >= 90, misroutes=len(wrong) <= 3,
                          latency=p95 <= 2 * results["rules"]["p95_ns"])
            metrics.update(checks=checks, thresholds_met=all(checks.values()))
        results[arm] = metrics
    return results


def historical():
    """Only the pinned old receipt is allowed to inherit input order from trial 274."""
    raw = (LAB / "trial274.json").read_text("utf8")
    require(digest(raw.encode()) == RECEIPT, "historical receipt drift")
    original = parse(raw)
    gold = cases(CORPUS, PIN)
    require(original["pin"] == PIN and original["arms"] ==
            ["rule", "enhanced", "direct", "previous", "hybrid"], "historical arm mismatch")
    rows = []
    for i, (case, old) in enumerate(zip(gold, original["rows"], strict=True)):
        require(old["index"] == i and old["status"] == 200, "historical request mismatch")
        columns = dict(zip(ARMS, (0, 2, 4)))
        rows.append(dict(id=case["id"], textHash=digest(case["text"].encode()),
                         ns={k: old["ns"][j] for k, j in columns.items()},
                         **{k: old["labels"][j] for k, j in columns.items()}))
    return score(dict(corpus=PIN, rows=rows), gold, PIN)


def evaluate(path, pin, response):
    old = cases(CORPUS, PIN)
    require(pin != PIN, "274 is regression-only")
    frozen = cases(path, pin, previous=old)
    return score(parse(response.read_text("utf8")), frozen, pin)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--holdout", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--responses", type=Path)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--historical", action="store_true")
    args = parser.parse_args()
    supplied = any((args.responses, args.holdout, args.sha256))
    if sum((args.self_test, args.historical, supplied)) > 1:
        parser.error("select exactly one evaluation mode")
    if args.self_test or args.historical:
        results = historical()
        if args.self_test:
            require([(r["correct"], r["misroutes"]) for r in results.values()] ==
                    [(35, 0), (75, 19), (62, 13)], "historical recount mismatch")
            print("PASS 274 historical recount only")
            return
        report = dict(status="historical_regression", corpus=PIN, scores=results)
    elif supplied:
        if not all((args.responses, args.holdout, args.sha256)):
            parser.error("--holdout, --sha256 and --responses must be supplied together")
        results = evaluate(args.holdout, args.sha256, args.responses)
        report = dict(status="external_unverified", corpus=args.sha256, scores=results)
    else:
        report = dict(status="pending", reason="fresh, independently audited evidence required")
    report["release_authorized"] = False
    print(json.dumps(report, indent=2))
    if supplied and not all(results[k]["thresholds_met"] for k in ARMS[1:]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
