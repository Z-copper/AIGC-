@echo off
REM ============================================================
REM  AIGC Comic Pipeline - one click start (all three services)
REM
REM  Real logic lives in launch.ps1; this file is only the entry point.
REM
REM  Two deliberate details:
REM   1) pushd + relative file name - this project path contains
REM      non-ASCII chars, and passing an absolute path from cmd to
REM      powershell.exe mangles it (the script then silently no-ops).
REM   2) output redirected to last-run.log - keeps a record of what
REM      happened, and avoids console-attach hangs in minimized windows.
REM ============================================================
title AIGC launcher
pushd "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "launch.ps1" > "last-run.log" 2>&1
popd
echo.
echo --- last-run.log ---
type "%~dp0last-run.log"
echo --------------------
echo Services run in their own windows. Close a window to stop it.
echo Use stop-all.bat to stop everything.
echo Press any key to close this window.
pause >nul
