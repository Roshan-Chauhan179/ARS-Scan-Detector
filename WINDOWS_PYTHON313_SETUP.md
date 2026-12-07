# Windows: build the backend on Python 3.13 (keeps your existing `.venv`)

Why: the project is tested on Python 3.11 to 3.13 and pins `SQLAlchemy>=2.0,<2.1`. A Python 3.15 environment resolved
SQLAlchemy 2.1.9, whose compiled `_row_cy` module Windows Application Control blocked.
Nothing below uninstalls Python, deletes `.venv`, or changes any security setting.

Run in PowerShell from the `backend` folder.

```powershell
py -0                         # list installed Pythons; look for 3.13
py -3.13 --version            # must print Python 3.13.x
```
If 3.13 is missing, install it from https://www.python.org/downloads/windows/ (Windows installer 64-bit, keep "py launcher" ticked).
It installs next to your other versions.

```powershell
py -3.13 -m venv .venv313
.\.venv313\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python tools\check_environment.py          # SQLAlchemy must be 2.0.x; every required line must say OK
python -m alembic upgrade head             # creates/updates the database, including the new cleanup_items table
python -m pytest -q                        # backend tests
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Check SQLAlchemy by hand: `python -c "import sqlalchemy; print(sqlalchemy.__version__)"` -> `2.0.x`.

## If Windows still blocks a compiled file
Run `python tools\check_environment.py --list-binaries` and note the file named in the error (the `.pyd`/`.dll`).
Do not work around it. Legitimate options:
1. Ask your administrator to allow the package through Application Control / Smart App Control (publisher or hash rule). The tool lists the files.
2. Run the backend in WSL2 (Ubuntu): `python3.13 -m venv .venv && pip install -r requirements.txt` there, start uvicorn on 127.0.0.1:8000, keep the Vite dev server on Windows. Note: the Recycle Bin is a Windows feature, so file removal under WSL2 will not use it. Use WSL2 for development only.
3. Docker Desktop with a Python 3.13 image (same caveat for the Recycle Bin).
SQLAlchemy 2.0 falls back to pure Python if its optional C extensions are blocked, so the version pin above usually avoids the problem entirely.

## Duplicates page "Internal Server Error"
A 500 there almost always means the database was never created or is behind (the failed `alembic upgrade head`) or the backend
did not start. After the steps above, open http://127.0.0.1:8000/api/health, then the Duplicates page. The API now answers a
missing schema with: "The database has not been set up or is out of date ... run: python -m alembic upgrade head".
