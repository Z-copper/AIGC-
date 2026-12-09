@echo off
REM agent-runtime service window (port 8002, LLM_MODE=real)
set ROOT=%~dp0..
cd /d "%ROOT%\backend\python"
set LLM_MODE=real
set PYTHONIOENCODING=utf-8
"%ROOT%\.venv\Scripts\python.exe" -m agent_runtime.service
pause
