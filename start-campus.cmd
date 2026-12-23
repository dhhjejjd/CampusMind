@echo off
rem Compatibility entry. New documentation and automation use the branded launcher.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-campus.ps1" %*
exit /b %errorlevel%
