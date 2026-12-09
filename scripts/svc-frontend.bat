@echo off
REM frontend dev server window (port 5173), node by absolute path (npx.ps1 is not cmd-friendly)
set ROOT=%~dp0..
cd /d "%ROOT%\frontend"
"C:\Users\lenovo\.workbuddy\binaries\node\versions\22.23.4-6\node.exe" node_modules\vite\bin\vite.js --port 5173
pause
