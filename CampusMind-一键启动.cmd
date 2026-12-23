@echo off
setlocal
cd /d "%~dp0"
echo CampusMind one-click launcher (Docker-free Windows mode)
set "CAMPUS_ENABLE_FACE=1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-campus.ps1" %*
set "CAMPUS_EXIT=%errorlevel%"
if not "%CAMPUS_EXIT%"=="0" (
  echo.
  echo CampusMind failed to start. Review .runtime\startup-^<port^>.out.log and .err.log.
  if not defined CAMPUS_NO_PAUSE pause
)
endlocal & exit /b %CAMPUS_EXIT%
