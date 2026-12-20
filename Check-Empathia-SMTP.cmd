@echo off
setlocal
cd /d "%~dp0"
set /p PY=<.tmp\model-python.path
set "PYTHONPATH=%CD%\backend\.venv\Lib\site-packages"
cd backend
"%PY%" -B check_smtp.py
pause
