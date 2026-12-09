@echo off
REM Service status - real logic in status.ps1
REM Relative path on purpose, see the note in start-all.bat.
title AIGC status
pushd "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "status.ps1"
popd
echo.
echo Press any key to close.
pause >nul
