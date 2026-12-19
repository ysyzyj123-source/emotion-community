@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launch_desktop.ps1" -PublicWeb
if errorlevel 1 (
  echo.
  pause
  exit /b 1
)
exit /b 0
