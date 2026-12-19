@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\create_stop_shortcut.ps1"
if errorlevel 1 pause
