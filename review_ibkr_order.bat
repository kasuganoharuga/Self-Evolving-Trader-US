@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
title IBKR - Manual Order Review
"usdesk\local\venv\Scripts\python.exe" -m usdesk.review
pause
