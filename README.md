# ARS Scan Detector

**File and Folder Scanning & Detection System** for Windows 10 and 11 (short name: ARS). It scans folders you choose,
finds exact duplicate files by content (SHA-256, not by name) and similar text documents (local TF-IDF and cosine similarity),
and only ever moves files to the Windows Recycle Bin after explicit confirmation.
All scanning happens on your own computer. No file is uploaded anywhere and no paid service or API key is used.
There is no machine-learning model or cloud AI in the code; duplicate detection is ordinary hashing.

> **Renamed.** This project was previously called SmartScan AI. Only the visible name, window titles, executable and installer
> names changed. Internal identifiers were kept on purpose so existing data and settings still work: the `SMARTSCAN_*`
> environment variables, the `X-SmartScan-Token` header, the `smartscan.db` file name, the `%LOCALAPPDATA%\SmartScanAI` data folder,
> `smartscan_agent.py`, and the `smartscan.theme` browser setting. The repository and folder names are unchanged.

> **Windows blocks a DLL (`Application Control policy has blocked this file`)?** Read the last section of `INSTALLATION.md`, and run `python tools\check_environment.py` in `backend`.

## Project status (read first)

Updated 2026-11-28. See `FEATURE_STATUS.md` for the per-feature table and `TEST_REPORT.md` for exact results.

**Verified by running (Linux, not Windows):** exact-duplicate scanner and deletion service, multi-folder scanning core,
extension statistics, Windows-junction handling (simulated), local similarity engine (TF-IDF, cosine, TXT/PDF/DOCX),
request-size limit, local-agent helpers, API-client unit tests. 58 backend tests passed, 1 skipped.

**Written but never executed** (the dependencies could not be installed in the environment used for development):
the FastAPI endpoints, database models and migrations 0002/0003, 41 API tests, the React frontend (never installed,
type-checked or built), the PyInstaller spec and Inno Setup script.

**Not tested at all:** anything on Windows, including the real Recycle Bin, the native folder dialog and the `.exe`.
No installer has been built. Use it only on test folders until you have run the tests below yourself.

## Features

| Feature | Status |
|---|---|
| Exact duplicates by SHA-256 (size prefilter), across one or many folders | Core verified; API untested |
| Safe deletion: preview, explicit confirm, Recycle Bin only, re-hash before removal | Service verified with a fake trash; real Recycle Bin untested |
| Local AI similarity (TF-IDF + cosine) saved to the database | Engine verified; API/DB/UI untested |
| Analytics and dashboard from real scan data | Written; untested |
| Local agent: one process serves API and UI on 127.0.0.1, folder dialog, data in `%LOCALAPPDATA%` | Helpers verified; whole agent untested |
| shadcn/ui components, dark/light, responsive layout | Written; never rendered |

## Screenshots

_No screenshots yet: the interface has not been built or run. Add them under `docs/screenshots/` after the first
successful `npm run build` and manual check._

## Technology stack

Python, FastAPI, SQLAlchemy 2, Alembic, SQLite, Pydantic, pytest; scikit-learn, numpy, pypdf, python-docx (local
similarity); React 19, TypeScript, Vite, Tailwind CSS 4, shadcn/ui (copied components), Radix, Recharts, lucide-react,
TanStack Query, sonner; PyInstaller and Inno Setup for Windows packaging. All free and open source; licenses are
listed in `OPEN_SOURCE_FRONTEND_RESEARCH.md` and `THIRD_PARTY_NOTICES.md`.

## Quick start

Full steps: `INSTALLATION.md`. Short version (PowerShell, from the project folder):

```powershell
cd backend; py -3.12 -m venv .venv; .venv\Scripts\Activate.ps1; pip install -r requirements.txt
cd ..\frontend; npm install; npm run build; cd ..\backend
python smartscan_agent.py        # builds the DB, serves API + UI at http://127.0.0.1:8765, opens the browser
```

Development mode (two terminals): `uvicorn app.main:app --host 127.0.0.1 --port 8000` in `backend`, `npm run dev` in `frontend`.
Tests: `pytest -v` in `backend`; `npm run typecheck`, `npm test`, `npm run build` in `frontend`.

## Requirements

- Windows 10 or 11
- Python 3.11 or newer (3.12 was used for development). Install from https://www.python.org/downloads/
  and tick "Add python.exe to PATH" and "py launcher" in the installer.
- Internet access for the one-time `pip install`
- Optional: Git, PostgreSQL (SQLite is the default and needs nothing extra)

Check Python in PowerShell:

```powershell
py -3.11 --version
```

If that fails, try `py --version` and make sure it prints 3.11 or higher.

## Installation

Open PowerShell and run, replacing the first path with where you unzipped the project:

```powershell
cd C:\path\to\smartscan-ai\backend
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If activation is blocked with "running scripts is disabled", allow scripts for your user only, then retry:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

Or use Command Prompt instead: `.venv\Scripts\activate.bat`.

Confirm the key packages installed:

```powershell
pip list
```

You should see fastapi, uvicorn, pydantic, sqlalchemy, alembic, send2trash, httpx, pytest, scikit-learn, numpy, pypdf and python-docx.

### Dependencies installed by requirements.txt

| Package | Purpose |
|---|---|
| fastapi, uvicorn | API framework and server |
| pydantic | Request and response validation |
| sqlalchemy, alembic | Database models and migrations |
| send2trash | Moves files to the Windows Recycle Bin |
| scikit-learn, numpy | TF-IDF vectors and cosine similarity (local) |
| pypdf, python-docx | Text extraction from PDF and DOCX files (local) |
| pytest, httpx | Running the test suite (httpx is used by FastAPI's test client) |

Versions are not pinned because they could not be verified when the file was written. After a successful
install and passing tests, run `pip freeze > requirements.lock.txt` to record exact versions.

### Optional: PostgreSQL driver

SQLite is the default. To use PostgreSQL, install a driver and set `SMARTSCAN_DB_URL` (see below):

```powershell
pip install "psycopg[binary]"
```

## Configuration

1. Copy the example file (from the `smartscan-ai` folder):

```powershell
cd ..
Copy-Item .env.example .env
```

2. Edit `.env` if needed. All variables are documented inside `.env.example`:

| Variable | Default | Meaning |
|---|---|---|
| SMARTSCAN_DB_URL | sqlite:///./smartscan.db | Database connection URL |
| SMARTSCAN_ALLOWED_ORIGINS | http://localhost:5173,http://127.0.0.1:5173 | Browser origins allowed to call the API |
| SMARTSCAN_ALLOWED_HOSTS | localhost,127.0.0.1 | Accepted Host headers (keep local) |
| SMARTSCAN_API_TOKEN | empty (disabled) | If set, requests must send `X-SmartScan-Token` |
| LOG_LEVEL | INFO | DEBUG, INFO, WARNING or ERROR |

### Load the .env file

The backend reads real environment variables and does not load `.env` automatically. Load it into the
current PowerShell session before running Alembic or the server:

```powershell
cd backend
Get-Content ..\.env | Where-Object { $_ -match '^\s*[^#\s].*=' } | ForEach-Object {
  $name, $value = $_ -split '=', 2
  Set-Item -Path "Env:$($name.Trim())" -Value $value.Trim()
}
```

If you skip this step, the defaults in the table above are used, which is fine for local SQLite development.
The default SQLite file is created in the folder you run commands from, so always run them from `backend`.

## Create the database

From the `backend` folder with the virtual environment active:

```powershell
alembic upgrade head
```

This creates the tables (migrations 0001 to 0003) in `smartscan.db`. Run it again after future updates.

## Run the tests

```powershell
pytest -v
```

The test run uses temporary folders and a fake Recycle Bin, so it does not touch your files. The API tests have never been run, so
report any failures.

## Start the backend

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- Interactive API docs: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/api/health
- Always keep `--host 127.0.0.1`. Do not bind to 0.0.0.0 and do not expose this port to the internet.
- During development you can add `--reload`.
- Stop the server with Ctrl+C.

### Quick manual check

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/scans -ContentType "application/json" `
  -Body '{"root_folder": "C:\\Users\\YourName\\Documents\\TestFolder"}'
```

Use a small test folder containing copies of files, not your real documents, for your first scans.

## How safety works

- A duplicate means identical SHA-256 content, regardless of file name or folder.
- Deletion needs two steps: a preview, then a confirm request with `"confirm": true`.
- The API accepts file ids from a finished scan, never raw paths, and only inside the scanned folder.
- The suggested keep copy and the last remaining copy of a group are never deleted.
- Each file is re-hashed immediately before removal. Changed, missing or locked files are skipped and reported.
- Files go to the Recycle Bin through send2trash; no file is ever permanently deleted. The one exception is the Empty Folders page, which permanently removes completely empty folders (no files, no subfolders) and never anything else. Recovery of files depends on
  Windows and the drive: network drives and some external drives have no Recycle Bin, so check before relying on it.
- Drive roots and Windows system folders cannot be scanned.

## Troubleshooting

| Problem | Fix |
|---|---|
| `py` is not recognized | Reinstall Python with the py launcher option, or use `python` |
| Activation script blocked | Run the `Set-ExecutionPolicy` command above |
| `no such table: scans` | Run `alembic upgrade head` from the `backend` folder |
| 400 Invalid host header | Call the API through `localhost` or `127.0.0.1` only |
| 403 Origin not allowed | Add the frontend origin to `SMARTSCAN_ALLOWED_ORIGINS` |
| 401 Missing or invalid API token | Send the `X-SmartScan-Token` header or clear `SMARTSCAN_API_TOKEN` |
| Port 8000 in use | Pick another with `--port 8001` |
| pip cannot download packages | Check your internet connection or proxy settings |

## Known limitations

- No pause/resume (cancel only). Folders must be given as absolute paths unless the local agent's folder dialog is used.
- Similarity is lexical (shared words), not semantic. Scanned PDFs have no text and are skipped (no OCR). Legacy `.doc`,
  `.rtf`, `.odt` and spreadsheets are unsupported. At most 5,000 documents per run. Groups can chain (see the minimum score).
- Windows long paths (over 260 characters) and the Recycle Bin on network or some external drives are untested.
- If `SMARTSCAN_API_TOKEN` is set, the bundled web UI cannot authenticate (a secret cannot be embedded in a browser bundle).
- No rate limiting. A database commit failure after files were moved to the Recycle Bin loses the deletion record.
- Windows executable packaging has never been built or run.

## Project layout

```
smartscan-ai/
  backend/
    app/            api/, core/ (scanner, deletion, similarity), services/, utils/, models, schemas
    migrations/     Alembic 0001 initial, 0002 multi-folder + extension stats, 0003 similarity
    smartscan_agent.py   local launcher (API + UI on 127.0.0.1)
    tests/          pytest suite
  frontend/src/     React app (pages/, components/ui = shadcn/ui, components/common.tsx, services/api.ts)
  packaging/        PyInstaller spec, build_windows.ps1, Inno Setup script (unverified)
  docs/api.md       Endpoint documentation
  *.md              INSTALLATION, USER_GUIDE, DEVELOPMENT, PRIVACY, TERMS, SECURITY, FEATURE_STATUS, TEST_REPORT, ...
```

## Licensing

No project LICENSE file has been added: the owner must choose one. Third-party code (shadcn/ui, MIT) is credited in
`THIRD_PARTY_NOTICES.md`.
