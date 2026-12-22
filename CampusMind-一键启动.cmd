@echo off
setlocal
cd /d "%~dp0"
echo CampusMind one-click launcher (Docker-free Windows mode)
set CAMPUS_ENABLE_FACE=1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-campus.ps1" %*
if errorlevel 1 (
  echo CampusMind failed to start.
  echo Check .runtime\startup-18088.out.log and startup-18088.err.log
  pause
)
endlocal
