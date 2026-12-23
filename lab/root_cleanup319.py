"""Keep archived root regressions under lab/regressions, not competition entry points."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "lab/regressions"
MOVED = ("agent_health.py", "health134.py", "plan_save310_regression.py", "resume-campus.ps1")
for name in MOVED:
    assert not (ROOT / name).exists(), name
    target = ARCHIVE / name
    assert target.is_file() and target.stat().st_size > 0, name
for name in ("CampusMind-一键启动.cmd", "CampusMind-一键停止.cmd", "start-campus.ps1", "stop-campus.ps1"):
    assert (ROOT / name).is_file(), name
for relative in ("health134.py", "plan_save310_regression.py"):
    assert "parents[2]" in (ARCHIVE / relative).read_text("utf-8-sig"), relative
assert "$root=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path" in (ARCHIVE / "resume-campus.ps1").read_text("utf-8-sig")
assert "不是主入口" in (ARCHIVE / "README.md").read_text("utf-8")
print("PASS archived root scripts stay under lab/regressions and primary launchers remain at root")
