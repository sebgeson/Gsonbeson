@echo off
setlocal
call "%~dp0Starta-Alfatest.cmd" --manual %*
set "result=%errorlevel%"
if "%~1"=="" if "%result%"=="10" pause >nul
if "%~1"=="" if "%result%"=="11" pause >nul
exit /b %result%
