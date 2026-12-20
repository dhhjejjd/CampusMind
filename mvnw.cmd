@echo off
setlocal
set "ROOT=%~dp0"
set "MVN=%ROOT%.runtime\apache-maven-3.10.3\bin\mvn.cmd"
if not exist "%MVN%" (
  echo Maven is missing. Bootstrapping the project-local distribution...
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ROOT%lab\bootstrap-maven.ps1"
  if errorlevel 1 exit /b %errorlevel%
)
call "%MVN%" %*
exit /b %errorlevel%
