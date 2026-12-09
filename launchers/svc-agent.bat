@echo off
REM agent-runtime service window (port 8002, real LLM)
REM Output is also appended to logs\agent-runtime.log so failures are diagnosable.
set ROOT=%~dp0..
cd /d "%ROOT%\backend\python"
set LLM_MODE=real
set PYTHONIOENCODING=utf-8
REM Image generation: real = call Jimeng CLI (about 3 credits per 2K image); mock = placeholder, no network, no cost
set JIMENG_IMAGE_MODE=real
REM Max characters per run (3 credits each). Keep it small until budget allows.
set JIMENG_IMAGE_MAX_CHARS=2
title agent-runtime :8002
if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"
echo. >> "%ROOT%\logs\agent-runtime.log"
echo ==== start %DATE% %TIME% ==== >> "%ROOT%\logs\agent-runtime.log"
"%ROOT%\.venv\Scripts\python.exe" -m agent_runtime.service >> "%ROOT%\logs\agent-runtime.log" 2>&1
echo.
echo [agent-runtime stopped]  log: logs\agent-runtime.log
pause
