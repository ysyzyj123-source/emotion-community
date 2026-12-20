@echo off
setlocal
call "%~dp0Stop-Empathia.cmd"
if errorlevel 1 exit /b 1
call "%~dp0Start-Empathia-Web.cmd"
exit /b %errorlevel%
