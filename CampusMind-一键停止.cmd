@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$p=Get-NetTCPConnection -LocalPort 18088 -State Listen -ErrorAction SilentlyContinue; if(-not $p){Write-Host 'CampusMind is not running'; exit 0}; $proc=Get-CimInstance Win32_Process -Filter ('ProcessId='+$p[0].OwningProcess); if($proc.CommandLine -notmatch 'campus|local_run|tomcat'){Write-Error 'Port 18088 belongs to another process'; exit 1}; Stop-Process -Id $p[0].OwningProcess -Force; Write-Host 'CampusMind stopped'"
if errorlevel 1 pause
endlocal
