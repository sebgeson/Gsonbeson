@echo off
setlocal
pushd "%~dp0.." || exit /b 1
where py.exe >nul 2>nul
if errorlevel 1 (
  python.exe -B -m examples.verify_alpha_replay %*
) else (
  py.exe -3 -B -m examples.verify_alpha_replay %*
)
set "result=%errorlevel%"
popd
exit /b %result%
