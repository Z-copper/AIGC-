@echo off
REM control-plane window (port 8080, http mode -> agent-runtime 8002)
set ROOT=%~dp0..
set JAVA_HOME=E:\jdk17
cd /d "%ROOT%\backend\java"
set LLM_MODE=real
set AGENT_RUNTIME_MODE=http
set AGENT_RUNTIME_URL=http://127.0.0.1:8002
set PYTHONIOENCODING=utf-8
"%JAVA_HOME%\bin\java.exe" -Dfile.encoding=UTF-8 -jar target\control-plane-0.1.0.jar
pause
