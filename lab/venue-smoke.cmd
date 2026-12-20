@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0venue-smoke.ps1" %*
if errorlevel 1 (
  echo.
  echo 换场验收未通过，请根据上面的提示处理后重试。
  exit /b 1
)
pause
