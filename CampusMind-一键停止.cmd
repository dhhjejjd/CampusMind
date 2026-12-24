@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop-campus.ps1" %*
if errorlevel 1 pause
endlocal
