@echo off
REM 本地三进程一键启动（Windows）。每个服务一个窗口，关窗口即停该服务。
setlocal
set ROOT=%~dp0..
cd /d "%ROOT%"

if not exist "%ROOT%\.venv\Scripts\python.exe" (
  echo [启动] 未找到 .venv，请先执行：
  echo   python -m venv .venv
  echo   .venv\Scripts\python.exe -m pip install -r backend\python\requirements.txt
  pause
  exit /b 1
)

if not exist "%ROOT%\backend\java\target\control-plane-0.1.0.jar" (
  echo [启动] 未找到 jar，开始构建...
  pushd "%ROOT%\backend\java"
  call mvnw.cmd -B package -DskipTests
  popd
)

if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"

echo [启动] 控制面 :8080
start "control-plane" cmd /k "cd /d %ROOT%\backend\java && set AGENT_RUNTIME_MODE=subprocess && set AGENT_RUNTIME_CMD=%ROOT%\.venv\Scripts\python.exe && set PYTHONIOENCODING=utf-8 && java -Dfile.encoding=UTF-8 -jar target\control-plane-0.1.0.jar"

echo [启动] 媒体网关 :8001
start "media-gateway" cmd /k "cd /d %ROOT%\backend\python\media_gateway && %ROOT%\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8001"

echo [启动] 前端 :5173
start "frontend" cmd /k "cd /d %ROOT%\frontend && npx vite --port 5173"

echo.
echo   前端     http://localhost:5173
echo   控制面   http://localhost:8080/api/runs
echo   媒体网关 http://localhost:8001/health
echo.
pause
