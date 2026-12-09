@echo off
REM agent-runtime service window (port 8002, real LLM)
REM Output is also appended to logs\agent-runtime.log so failures are diagnosable.
set ROOT=%~dp0..
cd /d "%ROOT%\backend\python"
set LLM_MODE=real
set PYTHONIOENCODING=utf-8
REM Image gen: real = call Jimeng CLI (about 3 credits per 2K image); mock = placeholder, no cost
set JIMENG_IMAGE_MODE=real
REM Max characters per run (3 credits each). Keep it small until budget allows.
set JIMENG_IMAGE_MAX_CHARS=2
REM Video: mock by default, switch to real to spend credits (about 2 per second)
set JIMENG_VIDEO_MODE=mock
set JIMENG_VIDEO_MAX_SHOTS=3
REM TTS: plan = list only, real = synthesize each line
set JIMENG_AUDIO_MODE=plan
REM Subtitles: soft = separate mp4 track | burn = render into picture | off = none
set JIMENG_SUBTITLE_MODE=soft
REM Face compare threshold (0-1, HOG cosine distance). Lower = stricter.
set JIMENG_IDENTITY_MAX_DIST=0.32
title agent-runtime :8002
if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"
echo. >> "%ROOT%\logs\agent-runtime.log"
echo ==== start %DATE% %TIME% ==== >> "%ROOT%\logs\agent-runtime.log"
"%ROOT%\.venv\Scripts\python.exe" -m agent_runtime.service >> "%ROOT%\logs\agent-runtime.log" 2>&1
echo.
echo [agent-runtime stopped]  log: logs\agent-runtime.log
pause
