# Repeatable Windows build. Run from the repository root in PowerShell. UNVERIFIED: never run in this project yet.
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "1/5 Frontend build"
Push-Location frontend
npm ci                      # requires package-lock.json (generate it once with `npm install` and commit it)
npm run build               # runs the TypeScript check, then vite build
Pop-Location

Write-Host "2/5 Python environment"
py -3.12 -m venv .build-venv
& .\.build-venv\Scripts\python.exe -m pip install --upgrade pip
& .\.build-venv\Scripts\python.exe -m pip install -r backend\requirements.txt pyinstaller

Write-Host "3/5 Backend tests (the build stops if they fail)"
Push-Location backend
& ..\.build-venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Backend tests failed" }
Pop-Location

Write-Host "4/5 PyInstaller"
& .\.build-venv\Scripts\python.exe -m PyInstaller packaging\smartscan.spec --noconfirm --distpath dist --workpath build

Write-Host "5/5 Done. Run dist\ARSScanDetector\ARSScanDetector.exe"
Write-Host "Optional installer: install Inno Setup (free) and run: iscc packaging\smartscan.iss"
