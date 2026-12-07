# Installation (Windows 10/11)

Nothing in this guide has been verified on Windows yet. Commands are standard, but report any that fail.

## Requirements
- Python 3.12 (3.11 works but cannot detect NTFS junctions via `os.path.isjunction`; a fallback is used). Tick "Add to PATH" and the `py` launcher.
- Node.js 20 or newer (for the web UI build). Git is optional.
- Internet access for the one-time `pip install` and `npm install` only. ARS Scan Detector itself never needs the internet.

## Option A: run from source as a local app
```powershell
cd smartscan-ai\backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..\frontend
npm install
npm run build
cd ..\backend
python smartscan_agent.py
```
The agent migrates the database, starts the server on `127.0.0.1:8765` (another port if busy) and opens your browser.
Data and logs live in `%LOCALAPPDATA%\SmartScanAI` (`smartscan.db`, `logs\smartscan.log`). Close the console window or press Ctrl+C to stop.
Run it a second time while it is open and it just reopens the browser.

If script activation is blocked: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`.

## Option B: development mode
Terminal 1 (`backend`): `alembic upgrade head`, then `uvicorn app.main:app --host 127.0.0.1 --port 8000`.
Terminal 2 (`frontend`): `npm run dev`, then open http://127.0.0.1:5173.

## Option C: Windows executable (not built or tested yet)
```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```
Produces `dist\ARSScanDetector\ARSScanDetector.exe`. Needs `package-lock.json` (run `npm install` once and keep the file).
Optional installer: install Inno Setup (free), then `iscc packaging\smartscan.iss`. Unsigned executables may trigger
Windows SmartScreen or antivirus warnings; code signing is not set up.

## Run the tests
- Backend: `cd backend; pytest -v`
- Frontend: `cd frontend; npm run typecheck; npm test; npm run build`

## Uninstall / remove data
Delete the program folder. Your scan history is separate: delete `%LOCALAPPDATA%\SmartScanAI` to remove it. Files you
moved to the Recycle Bin stay there until you empty it.

## Troubleshooting
See the table in `README.md`. If the browser shows "Backend unreachable", check the console window and `logs\smartscan.log`.

## One-click start (development mode)

Double-click **`START.bat`** in the project folder. It uses the existing virtual environment (looked up in `backend\.venv`, `backend\venv`, `.venv`, `venv`), runs the database migration only when the database is missing or behind (a copy of your database is saved first in `backend\db_backups\`), starts the backend on port 8000 and the frontend on port 5173 in the background, and opens http://127.0.0.1:5173. Ports already served by this app are reused, never started twice; a port used by another program is reported and nothing is started. Packages are never reinstalled (`npm install` runs only if `frontend\node_modules` is missing). Logs are in `.ars-run\`. Double-click **`STOP.bat`** to stop the servers; it only stops processes that `START.bat` launched. The logic is in `launcher\ars_launcher.py`. This uses the development database `backend\smartscan.db`, which is separate from the packaged app's data folder.

## Run on Windows with PowerShell (development: two servers)

Use Python 3.11, 3.12 or 3.13 (64-bit). Replace the path with your own.

**Terminal 1: backend (always run alembic and uvicorn from the `backend` folder, because the default database path `./smartscan.db` is relative)**
```powershell
cd C:\path\to\smartscan-ai\backend
py -3.12 -m venv .venv                       # skip if .venv already exists
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools\check_environment.py     # shows which packages load, and whether the database is migrated
.\.venv\Scripts\python.exe -m alembic upgrade head        # creates / updates smartscan.db
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
(Calling `.venv\Scripts\python.exe` directly avoids the PowerShell execution-policy prompt for `Activate.ps1`. You may activate instead with `.\.venv\Scripts\Activate.ps1`.)
The FastAPI entry point is `app.main:app`. Interactive API docs: http://127.0.0.1:8000/docs (title: ARS Scan Detector API).

**Terminal 2: frontend**
```powershell
cd C:\path\to\smartscan-ai\frontend
npm install
npm run dev
```
Open http://127.0.0.1:5173. The dev server forwards `/api` to `http://127.0.0.1:8000` (see `frontend/vite.config.ts`), so the backend must be running on port 8000. A page error that only says "Internal Server Error" / "returned HTTP 500 without details" usually means the backend is not running there, or the database was not migrated; the backend console shows the real error.

**Single-window mode (built UI served by the local agent, port 8765)**
```powershell
cd C:\path\to\smartscan-ai\frontend ; npm run build
cd ..\backend ; .\.venv\Scripts\python.exe smartscan_agent.py
```

**Checks**
```powershell
cd C:\path\to\smartscan-ai\backend  ; .\.venv\Scripts\python.exe -m pytest -q
cd C:\path\to\smartscan-ai\frontend ; npm run build ; npm test
```

## "DLL load failed ... An Application Control policy has blocked this file"

This is Windows (Smart App Control, App Control for Business / WDAC, or AppLocker) refusing to load an **unsigned compiled
Python extension (`.pyd`)** from your virtual environment. The module named in the error (`_row_cy`) belongs to SQLAlchemy's compiled
extensions in the 2.1 line (confirm with `pip show sqlalchemy`). Earlier versions of `requirements.txt` allowed any SQLAlchemy 2.x, so pip most likely installed 2.1.

What the project does about it (no security setting is changed):
- `requirements.txt` now pins `sqlalchemy>=2.0,<2.1`. SQLAlchemy 2.0 treats its compiled extensions as optional and falls back to
  pure Python if they cannot be loaded. If you already installed 2.1, run:
  `.\.venv\Scripts\python.exe -m pip install "sqlalchemy>=2.0,<2.1" --force-reinstall`
- numpy and scikit-learn are now imported only when you run similarity analysis. If Windows blocks them, scanning, duplicates,
  history and settings still work; the Similar Documents page shows a clear "unavailable" message instead of the whole API failing.
- `tools\check_environment.py` loads every dependency and reports **OK / BLOCKED / MISSING** for each, plus the database state.
  `--list-binaries` prints every compiled file in the venv.

**Not fixable in code:** `pydantic-core` (needed by FastAPI) is a compiled Rust extension with no pure-Python fallback. If
`check_environment.py` shows it as BLOCKED, the API cannot run in that environment. Legitimate options:
1. **Find what was blocked.** Event Viewer > Applications and Services Logs > Microsoft > Windows > CodeIntegrity > Operational
   (events 3077/3076 name the file and the policy). AppLocker blocks are under Microsoft > Windows > AppLocker.
2. **Managed PC (work/school):** send the administrator the output of `check_environment.py --list-binaries` and the event details,
   and ask them to allow the files by publisher, hash or folder in the App Control / AppLocker policy. Administrator approval is required.
3. **Personal PC with Smart App Control:** it cannot allow individual files. Its only setting is On/Off, and turning it Off is a
   Windows Security decision that only you should make. If you do not want to change it, run the backend in WSL2 (Ubuntu) or Docker
   instead; the same `requirements.txt` works there, and the browser still talks to `http://127.0.0.1:8000`.
4. Do not copy `.pyd` files around or rename them to get past the block.
