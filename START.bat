@echo off
rem ============================================================================
rem  ARS Scan Detector - one-click start (backend + frontend + browser)
rem  Double-click this file. Use STOP.bat to stop the servers again.
rem  All logic lives in launcher\ars_launcher.py (standard library only).
rem ============================================================================
setlocal EnableExtensions
title ARS Scan Detector - Start
cd /d "%~dp0"

rem --- Find the existing virtual environment (checked in this order, never created or changed here)
set "PY="
call :findpy "backend\.venv"
call :findpy "backend\venv"
call :findpy ".venv"
call :findpy "venv"
if not defined PY goto :novenv

if not exist "%~dp0launcher\ars_launcher.py" goto :nolauncher

"%PY%" -u "%~dp0launcher\ars_launcher.py" start
if errorlevel 1 goto :failed

rem Success: keep this window for a few seconds so the status can be read, then close it.
ping -n 9 127.0.0.1 >nul
exit /b 0

:failed
echo.
echo   ARS Scan Detector did NOT start. Read the error message above.
echo   Logs (if the servers were launched): "%~dp0.ars-run"
echo.
pause
exit /b 1

:novenv
echo.
echo   ERROR: No Python virtual environment was found. Looked for python.exe in:
echo       "%~dp0backend\.venv\Scripts"   "%~dp0backend\venv\Scripts"
echo       "%~dp0.venv\Scripts"           "%~dp0venv\Scripts"
echo.
echo   Create it once, then double-click START.bat again (see INSTALLATION.md):
echo       cd /d "%~dp0backend"
echo       py -3.12 -m venv .venv
echo       .venv\Scripts\python.exe -m pip install -r requirements.txt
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
if exist "%~dp0%~1\Scripts\python.exe" set "PY=%~dp0%~1\Scripts\python.exe"
exit /b 0
