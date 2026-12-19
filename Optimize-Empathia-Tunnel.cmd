@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\set_tunnel_protocol.ps1" -Protocol http2
echo.
pause
