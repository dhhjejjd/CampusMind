"""Measure the full AI unittest suite, or read JaCoCo counters from mvn test."""

import argparse
from collections import Counter
import json
from pathlib import Path
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "target/site"


def rate(covered, total):
    return f"{covered}/{total} ({100 * covered / total:.2f}%)" if total else "n/a"


def verify_sources(report, root):
    """Reject a stale JaCoCo report before printing any coverage figures."""
    allowed = {p.relative_to(root).as_posix() for p in root.rglob("*.java")}
    reported, packages, classes = set(), set(), set()
    for package in report.findall("package"):
        name = package.get("name", "")
        if not name or name in packages:
            raise SystemExit(f"Missing or duplicate JaCoCo package: {name}")
        packages.add(name)
        files = [e.get("name") for e in package.findall("sourcefile")]
        owners = set()
        by_file = Counter()
        for item in package.findall("class"):
            binary = item.get("name", "")
            if binary in classes or binary.rpartition("/")[0] != name or not item.get("sourcefilename"):
                raise SystemExit(f"JaCoCo class without a valid source in {name}")
            classes.add(binary)
            owners.add(item.get("sourcefilename"))
            # Multiple classes can share a line. Instructions and branches are additive.
            for kind in ("INSTRUCTION", "BRANCH"):
                for key, count in counter_values(item, kind).items():
                    by_file[item.get("sourcefilename"), kind, key] += count
        if len(files) != len(set(files)) or set(files) != owners:
            raise SystemExit(f"JaCoCo source and class records disagree in {name}")
        for element in package.findall("sourcefile"):
            filename = element.get("name")
            source = f"{name}/{filename}"
            if source not in allowed or source in reported:
                raise SystemExit(f"Unexpected or duplicate JaCoCo source {source}, rebuild from clean sources")
            reported.add(source)
            for kind in ("INSTRUCTION", "BRANCH"):
                for key, count in counter_values(element, kind).items():
                    if by_file[filename, kind, key] != count:
                        raise SystemExit(f"JaCoCo {kind} totals disagree with classes in {source}")
    # An unannotated package-info.java may have no class file.
    missing = {p for p in allowed - reported if not p.endswith("/package-info.java")}
    if not reported or missing:
        raise SystemExit(f"Incomplete JaCoCo sources: {sorted(missing)}")


def number(element, field):
    value = element.get(field, "")
    if not value.isascii() or not value.isdecimal():
        raise SystemExit(f"Invalid JaCoCo {field}")
    return int(value)


def counter_values(element, kind):
    counters = element.findall(f"./counter[@type='{kind}']")
    if len(counters) > 1:
        raise SystemExit(f"Duplicate JaCoCo {kind} counter")
    return {k: number(counters[0], k) if counters else 0 for k in ("covered", "missed")}


def verify_totals(element):
    """Reconcile source lines with file, package and report counters before printing."""
    totals = Counter()
    if element.tag == "sourcefile":
        seen = set()
        for line in element.findall("line"):
            nr = number(line, "nr")
            hits = number(line, "ci")
            if not nr or nr in seen or hits + number(line, "mi") == 0:
                raise SystemExit(f"Invalid JaCoCo line {nr}")
            seen.add(nr)
            totals["INSTRUCTION", "covered"] += hits
            totals["INSTRUCTION", "missed"] += number(line, "mi")
            totals["LINE", "covered" if hits else "missed"] += 1
            totals["BRANCH", "covered"] += number(line, "cb")
            totals["BRANCH", "missed"] += number(line, "mb")
    else:
        for child in element.findall("package" if element.tag == "report" else "sourcefile"):
            totals.update(verify_totals(child))
    for kind in ("INSTRUCTION", "LINE", "BRANCH"):
        if any(n != totals[kind, k] for k, n in counter_values(element, kind).items()):
            raise SystemExit(f"Inconsistent JaCoCo {kind} counters in {element.get('name', element.tag)}")
    return totals


def java():
    report = ElementTree.parse(SITE / "jacoco/jacoco.xml")
    verify_sources(report, ROOT / "src/main/java")
    verify_totals(report.getroot())
    scopes = {
        "backend": report.getroot(),
        "campus.agent": report.find("./package[@name='campus/agent']"),
        "campus.access": report.find("./package[@name='campus/access']"),
        "campus.web": report.find("./package[@name='campus/web']"),
        "campus.infra": report.find("./package[@name='campus/infra']"),
        "CampusSecurity.java": report.find("./package[@name='campus']/sourcefile[@name='CampusSecurity.java']"),
    }
    rows = []
    for label, scope in scopes.items():
        if scope is None:
            raise SystemExit(f"Missing JaCoCo scope {label}")
        values = []
        for kind in ("LINE", "BRANCH"):
            counter = scope.find(f"./counter[@type='{kind}']")
            if counter is None:
                raise SystemExit(f"Missing {kind} counter for {label}")
            count = int(counter.attrib["covered"])
            values.append(f"{kind} " + rate(count, count + int(counter.attrib["missed"])))
        rows.append(" ".join((label, *values)))
    print("\n".join(rows))


def ai():
    from coverage import Coverage

    source = ROOT / "ai-service"
    SITE.mkdir(parents=True, exist_ok=True)
    cov = Coverage(source=[str(source)], omit=["*/test_*.py"], branch=True,
                   data_file=str(SITE / ".coverage"))
    with cov.collect():
        suite = unittest.defaultTestLoader.discover(str(source), pattern="test_*.py")
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or not result.testsRun or result.skipped:
        raise SystemExit("AI coverage requires a nonempty suite with no errors, failures or skips")
    cov.save()
    output = SITE / "ai-coverage.json"
    cov.json_report(outfile=str(output), pretty_print=True)
    cov.xml_report(outfile=str(SITE / "ai-coverage.xml"))
    report = json.loads(output.read_bytes())
    for label, counters in [("ai-service", report["totals"])] + [
        (Path(path).name, data["summary"]) for path, data in report["files"].items()
    ]:
        print(label, "STATEMENT", rate(counters["covered_lines"], counters["num_statements"]),
              "BRANCH", rate(counters["covered_branches"], counters["num_branches"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scope", choices=["java", "ai"])
    args = cli.parse_args()
    (java if args.scope == "java" else ai)()
