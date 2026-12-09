@echo off
REM media-gateway service window (port 8001, mock providers)
REM ??????????????????????? media-gateway ????
REM ??????? logs\media-gateway.log????????
set ROOT=%~dp0..
cd /d "%ROOT%\backend\python"
set PYTHONIOENCODING=utf-8
title media-gateway :8001
if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"
echo. >> "%ROOT%\logs\media-gateway.log"
echo ==== start %DATE% %TIME% ==== >> "%ROOT%\logs\media-gateway.log"
"%ROOT%\.venv\Scripts\python.exe" -m uvicorn media_gateway.app:app --host 127.0.0.1 --port 8001 >> "%ROOT%\logs\media-gateway.log" 2>&1
echo.
echo [media-gateway stopped]  log: logs\media-gateway.log
pause
