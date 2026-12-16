@echo off
setlocal
call "%~dp0Starta-Alfatest.cmd" --guided %*
set "result=%errorlevel%"
if "%~1"=="" if not "%result%"=="0" pause >nul
exit /b %result%
