@echo off
REM frontend dev server window (port 5173)
REM npx in a cmd window hits npx.ps1, so call node + vite.js directly.
set ROOT=%~dp0..
cd /d "%ROOT%\frontend"
title frontend :5173

set NODE=node
where node >nul 2>&1
if errorlevel 1 set NODE=C:\Users\lenovo\.workbuddy\binaries\node\versions\22.23.4-6\node.exe

if not exist "node_modules\vite\bin\vite.js" (
  echo [frontend] node_modules missing, running npm install...
  call npm install
)

"%NODE%" node_modules\vite\bin\vite.js --port 5173
echo.
echo [frontend stopped]
pause
