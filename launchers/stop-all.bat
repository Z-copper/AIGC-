@echo off
REM ============================================================
REM  AIGC Comic Pipeline - stop all three services
REM  Kills whatever is listening on 8002 / 8080 / 5173.
REM ============================================================
echo Stopping services on 8002 / 8080 / 5173 ...
call :killport 8002 agent-runtime
call :killport 8080 control-plane
call :killport 5173 frontend
echo.
echo Done.
ping -n 4 127.0.0.1 >nul
goto :eof

:killport
set FOUND=0
for /f "tokens=5" %%I in ('netstat -ano ^| findstr /r /c:":%1 .*LISTENING"') do (
  set FOUND=1
  echo   port %1 (%2^) - killing PID %%I
  taskkill /F /PID %%I >nul 2>&1
)
if "%FOUND%"=="0" echo   port %1 (%2^) - not running
goto :eof
