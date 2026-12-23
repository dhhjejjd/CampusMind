@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop-campus.ps1" %*
set "CAMPUS_EXIT=%errorlevel%"
if not "%CAMPUS_EXIT%"=="0" if not defined CAMPUS_NO_PAUSE pause
endlocal & exit /b %CAMPUS_EXIT%
