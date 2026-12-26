"""Fail-fast checks for the Java package boundary used by the delivery build."""
from pathlib import Path
import re

ROOT = Path(__file__).parents[1] / "src" / "main" / "java" / "campus"
UPPER = {"campus.web", "campus.event", "campus.venue", "campus.study", "campus.community"}

def main() -> None:
    wildcard = []
    infra_upward = []
    files = list(ROOT.rglob("*.java"))
    for path in files:
        text = path.read_text(encoding="utf-8")
        pkg = re.search(r"^package\s+([\w.]+);", text, re.M)
        package = pkg.group(1) if pkg else ""
        for number, line in enumerate(text.splitlines(), 1):
            if re.match(r"import\s+campus(?:\.[\w]+)?\.\*;", line):
                wildcard.append(f"{path}:{number}")
            if package == "campus.infra" and any(line == f"import {p}.*;" for p in UPPER):
                infra_upward.append(f"{path}:{number}")
    if wildcard or infra_upward:
        raise SystemExit("architecture boundary failed: " + ", ".join(wildcard + infra_upward))
    print(f"PASS architecture boundaries: {len(files)} Java files, no campus wildcard imports, infra has no upward imports")

if __name__ == "__main__":
    main()
