@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
where node >nul 2>&1 || (echo Please install Node.js LTS first. & goto fail)
if exist ".venv\Scripts\python.exe" goto deps
py -3.12 -m venv .venv
if errorlevel 1 py -3.11 -m venv .venv
if not exist ".venv\Scripts\python.exe" goto fail
:deps
set "PY=.venv\Scripts\python.exe"
if exist ".venv\fish-ready-v1" goto launch
"%PY%" -m pip install --disable-pip-version-check --timeout 90 -r requirements.txt
if errorlevel 1 goto fail
"%PY%" -m playwright install chromium
if errorlevel 1 goto fail
echo installed>.venv\fish-ready-v1
:launch
"%PY%" -X utf8 windows_local.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Startup failed. Check Python 3.12 with py launcher, Node.js LTS and network.
pause
exit /b 1
