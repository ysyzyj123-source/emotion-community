@echo off
setlocal
cd /d "%~dp0"
"..\..\.venv\Scripts\python.exe" -X utf8 -B demo.py
if errorlevel 1 pause
