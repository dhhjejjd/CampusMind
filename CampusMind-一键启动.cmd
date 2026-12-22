@echo off
setlocal
title CampusMind 一键启动
cd /d "%~dp0"
echo.
echo  CampusMind 正在启动（Windows 便携模式，不需要 Docker）
echo  首次启动会自动准备运行组件，请耐心等待。
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-campus.ps1" %*
if errorlevel 1 (
  echo.
  echo 启动失败，请查看 .runtime\startup-18088.out.log 和 startup-18088.err.log
  pause
)
endlocal
