@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
title IBKR - Review Scheduled Limit Order
"usdesk\local\venv\Scripts\python.exe" -m usdesk.schedule_review
pause
