@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop_empathia.ps1" %*
if errorlevel 1 (
  echo.
  echo If access was denied, right-click and Run as administrator.
  pause
  exit /b 1
)
exit /b 0
