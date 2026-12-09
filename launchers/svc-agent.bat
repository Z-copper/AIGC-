@echo off
REM agent-runtime service window (port 8002, real LLM)
set ROOT=%~dp0..
cd /d "%ROOT%\backend\python"
set LLM_MODE=real
set PYTHONIOENCODING=utf-8
title agent-runtime :8002
"%ROOT%\.venv\Scripts\python.exe" -m agent_runtime.service
echo.
echo [agent-runtime stopped]
pause
