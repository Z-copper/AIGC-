@echo off
REM control-plane service window (port 8080, http mode -> agent-runtime 8002)
set ROOT=%~dp0..
cd /d "%ROOT%\backend\java"
set JAVA_HOME=E:\jdk17
set LLM_MODE=real
set AGENT_RUNTIME_MODE=http
set AGENT_RUNTIME_URL=http://127.0.0.1:8002
set PYTHONIOENCODING=utf-8
title control-plane :8080
"%JAVA_HOME%\bin\java.exe" -Dfile.encoding=UTF-8 -jar target\control-plane-0.1.0.jar
echo.
echo [control-plane stopped]
pause
