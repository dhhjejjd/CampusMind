@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$p=Get-NetTCPConnection -LocalPort 18088 -State Listen -ErrorAction SilentlyContinue; if(-not $p){Write-Host 'CampusMind 当前没有在 18088 端口运行'; exit 0}; $proc=Get-CimInstance Win32_Process -Filter ('ProcessId='+$p[0].OwningProcess); if($proc.CommandLine -notmatch 'campus|local_run|tomcat'){Write-Error '18088 由其他程序占用，未执行停止'; exit 1}; Stop-Process -Id $p[0].OwningProcess -Force; Write-Host 'CampusMind 已停止'"
if errorlevel 1 pause
endlocal
