# PyInstaller spec for ARS Scan Detector (Windows). UNVERIFIED: not built or run yet.
# Build with packaging\build_windows.ps1, which builds the frontend first.
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

root = Path(SPECPATH).parent
backend, dist = root / "backend", root / "frontend" / "dist"
if not (dist / "index.html").is_file():
    raise SystemExit("frontend/dist is missing. Run `npm run build` in frontend/ first.")

hidden = (collect_submodules("uvicorn") + collect_submodules("app") + collect_submodules("sqlalchemy.dialects.sqlite")
          + collect_submodules("alembic") + ["send2trash.win", "send2trash.plat_win", "tkinter", "sklearn.utils._typedefs",
          "sklearn.neighbors._partition_nodes", "email.mime.text"])
datas = [(str(dist), "frontend_dist"), (str(backend / "migrations"), "migrations")] + collect_data_files("sklearn") \
        + collect_data_files("docx") + collect_data_files("pypdf")

a = Analysis([str(backend / "smartscan_agent.py")], pathex=[str(backend)], datas=datas, hiddenimports=hidden,
             excludes=["pytest", "matplotlib", "IPython", "pandas"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ARSScanDetector", console=True, icon=str(root / "packaging" / "ars-scan-detector.ico"))  # console shows the URL and allows Ctrl+C
coll = COLLECT(exe, a.binaries, a.datas, name="ARSScanDetector")  # one-folder build: faster start, fewer antivirus false positives
