@echo off
REM One-click start for local dev: three separate windows, real LLM pipeline.
REM Close a window to stop that service. Fully decoupled from AI sessions.
setlocal
if not exist "%~dp0..\backend\java\target\control-plane-0.1.0.jar" (
  echo [start] jar not found, building...
  pushd "%~dp0..\backend\java"
  call mvnw.cmd -B package -DskipTests
  popd
)
start "agent-runtime" cmd /k "%~dp0svc-agent.bat"
start "control-plane" cmd /k "%~dp0svc-control.bat"
start "frontend" cmd /k "%~dp0svc-frontend.bat"
echo.
echo   frontend       http://localhost:5173
echo   control-plane  http://localhost:8080/api/projects
echo   agent-runtime  http://localhost:8002/health
echo.
echo   Three windows started. Closing a window stops that service.
pause
