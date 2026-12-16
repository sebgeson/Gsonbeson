@echo off
setlocal DisableDelayedExpansion
set "PYTHONUTF8=1"
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
set "where=%SystemRoot%\System32\where.exe"
set "findstr=%SystemRoot%\System32\findstr.exe"
pushd "%~dp0SmartPriceAI" >nul 2>nul || goto missing_package

rem Only run real interpreters, not the Windows Store aliases.
for /f "delims=" %%P in ('"%where%" python.exe 2^>nul') do if /i not "%%~dpP"=="%LOCALAPPDATA%\Microsoft\WindowsApps\" (
  "%%P" -I -c "import sys; sys.exit(not (sys.version_info[0] == 3 and sys.version_info[1] >= 10))" >nul 2>nul
  if not errorlevel 1 (
    set "exe=%%P"
    goto run_python
  )
)


rem A Python manager can install a runtime without adding it to PATH.
rem Look for the per-user interpreter. Never invoke a generic Store alias.
if defined LOCALAPPDATA for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-3.*" "%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" (
  "%%D\python.exe" -I -c "import sys; sys.exit(not (sys.version_info[0] == 3 and sys.version_info[1] >= 10))" >nul 2>nul
  if not errorlevel 1 (
    set "exe=%%D\python.exe"
    goto run_python
  )
)

rem A launcher alone is not a Python runtime. List existing runtimes first.
for /f "delims=" %%P in ('"%where%" py.exe 2^>nul') do if /i not "%%~dpP"=="%LOCALAPPDATA%\Microsoft\WindowsApps\" (
  "%%P" -0p 2>nul | "%findstr%" /R /C:"^ *-V:3" /C:"^ *-3" >nul
  if not errorlevel 1 (
    "%%P" -3 -I -c "import sys; sys.exit(not (sys.version_info[0] == 3 and sys.version_info[1] >= 10))" >nul 2>nul
    if not errorlevel 1 (
      set "exe=%%P"
      goto run_launcher
    )
  )
)
popd
1>&2 echo SmartPrice kan inte starta. Python 3.10 eller senare i Python 3-serien hittades inte.
1>&2 echo Installera Python 3 via https://www.python.org/downloads/windows/
1>&2 echo Bocka i "Add python.exe to PATH" om alternativet visas. Starta sedan testet igen.
1>&2 echo Se START-HAR.txt. Inget installerades automatiskt.
if "%~1"=="" pause >nul
exit /b 10

:run_python
"%exe%" -B -m alfaprov %*
goto finished

:run_launcher
"%exe%" -3 -B -m alfaprov %*
goto finished

:finished
set "result=%errorlevel%"
popd
exit /b %result%

:missing_package
1>&2 echo SmartPrice kan inte starta. Packa upp hela ZIP-filen innan du startar testet.
if "%~1"=="" pause >nul
exit /b 11
