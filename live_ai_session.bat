@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
title IBKR - LIVE AI - Interactive approval required
"usdesk\local\venv\Scripts\python.exe" -m usdesk.live_ai
pause
