"""Keep both Maven CI jobs on bounded retries with a mirror fallback."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
workflow = (ROOT / ".github/workflows/ci.yml").read_text("utf-8")
runner = (ROOT / "lab/run_maven_ci.sh").read_text("utf-8")

assert "bash lab/run_maven_ci.sh package" in workflow
assert "bash lab/run_maven_ci.sh verify" in workflow
assert ". .private/compose.env" in workflow
assert "mvn -B -Pstack-it verify" not in workflow
assert "set -euo pipefail" in runner
assert "for delay in 0 15 45" in runner
assert "grep -Eq 'HTTP Status: (429|5[0-9][0-9])" in runner
assert "lab/central205.xml package" in runner
assert "lab/central205.xml -Pstack-it verify" in runner
print("PASS Maven CI jobs use bounded retries and mirror fallback")
