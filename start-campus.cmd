@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-campus.ps1" %*
if errorlevel 1 (
  echo.
  echo CampusMind could not be started. See .runtime\startup.log.
  pause
)
endlocal

\r\n