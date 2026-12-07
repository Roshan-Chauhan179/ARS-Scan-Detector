@echo off
rem ============================================================================
rem  ARS Scan Detector - stop the servers that START.bat launched
rem  Only processes recorded by START.bat are stopped; anything else is left alone.
rem ============================================================================
setlocal EnableExtensions
title ARS Scan Detector - Stop
cd /d "%~dp0"

rem --- Prefer the project's virtual environment; the launcher only needs the standard library
set "PY="
call :findpy "backend\.venv"
call :findpy "backend\venv"
call :findpy ".venv"
call :findpy "venv"
if not defined PY (
  where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto :nopython

if not exist "%~dp0launcher\ars_launcher.py" goto :nolauncher

%PY% -u "%~dp0launcher\ars_launcher.py" stop
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
  ping -n 5 127.0.0.1 >nul
  exit /b 0
)
pause
exit /b %RC%

:nopython
echo.
echo   ERROR: Python was not found, so the servers cannot be stopped from here.
echo   Close them in Task Manager (look for python.exe and node.exe), or restart the computer.
echo.
pause
exit /b 1

:nolauncher
echo.
echo   ERROR: "%~dp0launcher\ars_launcher.py" is missing. Restore the "launcher" folder from your project copy.
echo.
pause
exit /b 1

:findpy
if defined PY exit /b 0
if exist "%~dp0%~1\Scripts\python.exe" set "PY="%~dp0%~1\Scripts\python.exe""
exit /b 0
