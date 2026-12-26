@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PY=usdesk\local\venv\Scripts\python.exe"
if exist "%PY%" goto check
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m venv usdesk\local\venv
) else (
  py -3.12 -m venv usdesk\local\venv
)
if errorlevel 1 goto fail
:check
"%PY%" -c "import fastapi, uvicorn, httpx, exchange_calendars, ib_async, pandas" >nul 2>&1
if errorlevel 1 (
  "%PY%" -m pip install -r usdesk\requirements.txt
  if errorlevel 1 goto fail
)
if exist "usdesk\local\Desktop\USDesk.exe" (
  start "" "%~dp0usdesk\local\Desktop\USDesk.exe"
  exit /b 0
)
"%PY%" -m usdesk.launch
if errorlevel 1 goto fail
exit /b 0
:fail
echo Could not launch US Trader. Check the messages above.
pause
exit /b 1
