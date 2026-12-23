"""Keep the Windows competition entry point aligned with its automated acceptance."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def text(relative):
    return (ROOT / relative).read_text("utf-8-sig")


start_cmd = text("CampusMind-一键启动.cmd")
stop_cmd = text("CampusMind-一键停止.cmd")
start = text("start-campus.ps1")
stop = text("stop-campus.ps1")
guide = text("docs/LOCAL-WEB-WINDOWS.md")
workflow = text(".github/workflows/ci.yml")
smoke = text("lab/windows-launcher-smoke.ps1")

assert "set \"CAMPUS_EXIT=%errorlevel%\"" in start_cmd
assert "exit /b %CAMPUS_EXIT%" in start_cmd
assert "CAMPUS_NO_PAUSE" in start_cmd
assert "startup-18088" not in start_cmd
assert "stop-campus.ps1" in stop_cmd and "exit /b %CAMPUS_EXIT%" in stop_cmd
assert "Get-NetTCPConnection" not in stop_cmd

for required in ("[switch]$NoBrowser", "[int]$TimeoutSeconds", "/api/board",
                 "instance-$Port.json", "UseShellExecute = $true", "Test-WarNeedsBuild",
                 "cleanup exit", "starting = $true", "wrapperPid = 0"):
    assert required in start, required
assert "taskkill" not in stop
assert "Get-ProcessTreeIds" not in stop and "Test-CampusWorkerProcess" not in stop
for required in ("wrapperPid", "dataDirectory", "No process was stopped",
                 "Get-RecordedTargets", "launcher-$Port.ps1", "java.exe", "python.exe",
                 "Test-CommandOptionPath", "Test-CommandJavaTomcatBase",
                 "Test-CommandTomcatClasspath", "-Dcatalina.base=",
                 "webapps\\ROOT\\WEB-INF\\", "-Dcampus.rmiPort=",
                 "-Dcampus.rmiServicePort="):
    assert required in stop, required
assert "Test-CommandNamesPath" not in start
assert "Test-CommandNamesPath" not in stop
assert "if ($otherPort -eq $Port" not in start
for required in ("a second port refuses an active data directory",
                 "nested Tomcat and unrelated RMI",
                 "concurrent same-port start honors the live starting marker"):
    assert required in smoke, required

assert "**`CampusMind-一键启动.cmd`**" in guide
assert "local-web.log" not in guide
assert "lab\\open-local.ps1" not in guide
assert "windows-launcher-smoke.ps1" in guide

assert "windows-launcher:" in workflow
assert "runs-on: windows-latest" in workflow
assert "lab\\windows-launcher-smoke.ps1" in workflow
assert "python -B lab/windows_launcher331.py" in workflow

print("PASS Windows launcher docs, ownership checks and CI acceptance stay aligned")
