"""Measure the full AI unittest suite, or read JaCoCo counters from mvn test."""

import argparse
import json
from pathlib import Path
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "target/site"


def rate(covered, total):
    return f"{covered}/{total} ({100 * covered / total:.2f}%)" if total else "n/a"


def java():
    report = ElementTree.parse(SITE / "jacoco/jacoco.xml")
    scopes = {
        "backend": report.getroot(),
        "campus.agent": report.find("./package[@name='campus/agent']"),
        "campus.access": report.find("./package[@name='campus/access']"),
        "campus.web": report.find("./package[@name='campus/web']"),
        "campus.infra": report.find("./package[@name='campus/infra']"),
        "CampusSecurity.java": report.find("./package[@name='campus']/sourcefile[@name='CampusSecurity.java']"),
    }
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
        print(label, *values)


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
