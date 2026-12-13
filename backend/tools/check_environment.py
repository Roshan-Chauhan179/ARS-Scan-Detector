r"""Checks that the backend's Python packages load, and that the database is migrated. Standard library only, so it
still runs when a compiled package is blocked (for example by Windows Application Control / Smart App Control).

Run from the backend folder:   python tools\check_environment.py
Optional:                      python tools\check_environment.py --list-binaries   (compiled files an administrator may need to allow)

Exit code 0 = everything required loads, 1 = a required package is missing or blocked.
"""
import importlib, importlib.metadata as md, os, re, sqlite3, sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
# name -> (import name, required?, what needs it)
CHECKS = [
    ("fastapi", "fastapi", True, "the web API"),
    ("uvicorn", "uvicorn", True, "starting the server"),
    ("pydantic", "pydantic", True, "request/response models"),
    ("pydantic-core", "pydantic_core", True, "pydantic (compiled Rust extension, no pure-Python fallback)"),
    ("SQLAlchemy", "sqlalchemy", True, "database access"),
    ("SQLAlchemy engine rows", "sqlalchemy.engine.row", True, "reading query results (the module named in 'DLL load failed ... _row_cy')"),
    ("alembic", "alembic", True, "database migrations"),
    ("send2trash", "send2trash", False, "moving files to the Recycle Bin"),
    ("numpy", "numpy", False, "similar-document detection only"),
    ("scikit-learn", "sklearn.feature_extraction.text", False, "similar-document detection only"),
    ("pypdf", "pypdf", False, "reading PDFs for similarity"),
    ("python-docx", "docx", False, "reading DOCX for similarity"),
]
BLOCK_HINTS = ("application control", "blocked this file", "blocked by", "smart app control", "dll load failed")


def classify(exc: BaseException) -> str:
    """'blocked' when the message looks like a policy block, 'missing' when the package is not installed, else 'error'."""
    text = str(exc).lower()
    if isinstance(exc, ModuleNotFoundError) and "dll" not in text:
        return "missing"
    if any(h in text for h in BLOCK_HINTS):
        return "blocked"
    return "error"


def check_import(module: str):
    try:
        importlib.import_module(module)
        return "ok", ""
    except BaseException as e:  # noqa: BLE001  (a failing C extension can raise unusual types)
        return classify(e), (str(e).splitlines() or [type(e).__name__])[0][:180]


def version_of(dist: str) -> str:
    try:
        return md.version(dist)
    except Exception:
        return "?"


def migration_head() -> str | None:
    """Latest Alembic revision id, read from migrations/versions without importing Alembic. Handles both
    `revision = "x"` / `down_revision = "y"` and the tuple form `revision, down_revision = "x", "y"`."""
    q = r"""["']([^"']+)["']"""
    revs = {}
    for f in (BACKEND / "migrations" / "versions").glob("*.py"):
        text = f.read_text(encoding="utf-8")
        tup = re.search(r"^revision\s*,\s*down_revision\s*=\s*" + q + r"\s*,\s*(None|" + q + ")", text, re.M)
        if tup:
            rev, down = tup.group(1), tup.group(3)
        else:
            r = re.search(r"^revision\s*=\s*" + q, text, re.M)
            d = re.search(r"^down_revision\s*=\s*(None|" + q + ")", text, re.M)
            rev, down = (r.group(1) if r else None), (d.group(2) if d else None)
        if rev:
            revs[rev] = down
    heads = set(revs) - {d for d in revs.values() if d}
    return sorted(heads)[0] if heads else None


def sqlite_path() -> Path | None:
    url = os.getenv("SMARTSCAN_DB_URL", "sqlite:///./smartscan.db")
    m = re.match(r"sqlite:///(.+)$", url)
    if not m:
        return None
    p = Path(m.group(1))
    return p if p.is_absolute() else Path.cwd() / p


def check_database() -> list[str]:
    out, url = [], os.getenv("SMARTSCAN_DB_URL", "sqlite:///./smartscan.db")
    p = sqlite_path()
    if p is None:
        return [f"database: not SQLite ({url.split('://')[0]}); table check skipped"]
    out.append(f"database file: {p}  (relative URLs depend on the folder you run from: use the backend folder for both alembic and uvicorn)")
    if not p.exists():
        return out + ["  -> file does not exist yet. Run: python -m alembic upgrade head"]
    # ``file:C:/...`` is interpreted differently by SQLite on Windows and can
    # fail to open an existing absolute path.  Path.as_uri() produces the
    # portable ``file:///C:/...`` form (and correctly escapes spaces).
    con = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True)
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        want = {"scans", "files", "duplicate_groups", "duplicate_group_files", "scan_roots", "scan_extension_stats", "similarity_runs", "cleanup_items"}
        cur = con.execute("SELECT version_num FROM alembic_version").fetchone() if "alembic_version" in tables else None
        head = migration_head()
        out.append(f"migration version in database: {cur[0] if cur else 'none'}; latest in code: {head}")
        missing = sorted(want - tables)
        if missing:
            out.append(f"  -> missing tables: {', '.join(missing)}. Run: python -m alembic upgrade head")
        elif cur and head and cur[0] != head:
            out.append("  -> database is behind the code. Run: python -m alembic upgrade head")
        else:
            out.append("  -> tables present and migration is current")
    finally:
        con.close()
    return out


def compiled_files() -> list[Path]:
    found = []
    for base in {Path(p) for p in sys.path if p.endswith("site-packages")}:
        found += [f for f in base.rglob("*") if f.suffix.lower() in (".pyd", ".dll", ".so")]
    return sorted(found)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    print(f"Python {sys.version.split()[0]} ({sys.platform}, {'64' if sys.maxsize > 2**32 else '32'}-bit)")
    print(f"Interpreter: {sys.executable}")
    if sys.version_info[:2] > (3, 13):
        print("NOTE: Python 3.14 or newer is outside this project's tested range (3.11 to 3.13). Prefer Python 3.13: py -3.13 -m venv .venv313")
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    print(f"Virtual environment: {'yes' if in_venv else 'NO (activate .venv first)'}\n")
    bad_required = bad_optional = False
    for name, module, required, why in CHECKS:
        state, detail = check_import(module)
        tag = {"ok": "OK     ", "blocked": "BLOCKED", "missing": "MISSING", "error": "ERROR  "}[state]
        print(f"[{tag}] {name:<24} {version_of(name)}  - {why}")
        if state != "ok":
            print(f"          {detail}")
            bad_required |= required
            bad_optional |= not required
    print()
    try:
        import sqlalchemy
        v = sqlalchemy.__version__
        print(f"SQLAlchemy {v}: " + ("2.1 or newer ships Cython-compiled row/util modules; run: pip install \"sqlalchemy>=2.0,<2.1\"" if tuple(int(x) for x in re.findall(r"\d+", v)[:2]) >= (2, 1) else "2.0 line; falls back to pure Python if its optional C extensions are blocked"))
    except BaseException:
        pass
    print("\n" + "\n".join(check_database()))
    if "--list-binaries" in argv:
        files = compiled_files()
        print(f"\n{len(files)} compiled files in site-packages (give this list to the administrator who manages Application Control):")
        print("\n".join(f"  {f}" for f in files))
    print()
    if bad_required:
        print("RESULT: a REQUIRED package is missing or blocked. The API cannot start until this is fixed (see README 'Application Control').")
        return 1
    if bad_optional:
        print("RESULT: the API can start. Some optional features are unavailable (listed above); duplicate scanning does not need them.")
        return 0
    print("RESULT: all packages load.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

