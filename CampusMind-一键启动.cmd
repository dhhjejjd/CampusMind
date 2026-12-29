@echo off
setlocal
cd /d "%~dp0"
echo CampusMind one-click launcher (Docker-free Windows mode)
if not defined CAMPUS_ENABLE_FACE (
  if "%CAMPUS_FULL_AI%"=="1" (
    set "CAMPUS_ENABLE_FACE=1"
  ) else if exist "%~dp0.runtime\face-models\anti-spoof-mn3.onnx" (
    if exist "%~dp0.runtime\models\buffalo_l\w600k_r50.onnx" (
      set "CAMPUS_ENABLE_FACE=1"
    ) else (
      set "CAMPUS_ENABLE_FACE=0"
    )
  ) else if exist "%~dp0.private\models\anti-spoof-mn3.onnx" (
    if exist "%~dp0.private\models\insightface\models\buffalo_l\w600k_r50.onnx" (
      set "CAMPUS_ENABLE_FACE=1"
    ) else (
      set "CAMPUS_ENABLE_FACE=0"
    )
  ) else (
    set "CAMPUS_ENABLE_FACE=0"
  )
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-campus.ps1" %*
if errorlevel 1 (
  echo CampusMind failed to start.
  echo Check .runtime\startup-18088.out.log and startup-18088.err.log
  pause
)
endlocal
