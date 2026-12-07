"""Tests for tools/check_environment.py and for the 'similarity unavailable' behaviour (no database or web framework needed)."""
import importlib.abc, sqlite3, sys
from pathlib import Path

from tools import check_environment as env


def test_classify_blocked_missing_and_other():
    assert env.classify(ImportError("DLL load failed while importing _row_cy: An Application Control policy has blocked this file.")) == "blocked"
    assert env.classify(ModuleNotFoundError("No module named 'fastapi'")) == "missing"
    assert env.classify(ImportError("cannot import name 'x'")) == "error"


def test_migration_head_matches_latest_revision_file():
    head = env.migration_head()
    assert head and any(head in f.read_text(encoding="utf-8") for f in (Path(env.BACKEND) / "migrations" / "versions").glob("*.py"))


def test_database_check_reports_missing_file_missing_tables_and_current(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    monkeypatch.setenv("SMARTSCAN_DB_URL", f"sqlite:///{db.as_posix()}")
    assert any("does not exist" in l for l in env.check_database())
    con = sqlite3.connect(db); con.execute("CREATE TABLE scans (id integer)"); con.commit(); con.close()
    assert any("missing tables" in l for l in env.check_database())
    con = sqlite3.connect(db)
    for t in ("files", "duplicate_groups", "duplicate_group_files", "scan_roots", "scan_extension_stats", "similarity_runs", "cleanup_items"):
        con.execute(f"CREATE TABLE {t} (id integer)")
    con.execute("CREATE TABLE alembic_version (version_num text)"); con.execute("INSERT INTO alembic_version VALUES (?)", (env.migration_head(),))
    con.commit(); con.close()
    assert any("migration is current" in l for l in env.check_database())


def test_similarity_reports_unavailable_when_numpy_is_blocked(tmp_path):
    from app.core import similarity as sim
    saved = {m: sys.modules.pop(m) for m in list(sys.modules) if m == "numpy" or m.startswith(("numpy.", "sklearn"))}

    class Block(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path, target=None):
            if name == "numpy" or name.startswith("sklearn"):
                raise ImportError("DLL load failed while importing _multiarray_umath: An Application Control policy has blocked this file.")

    finder = Block(); sys.meta_path.insert(0, finder)
    try:
        a = tmp_path / "a.txt"; a.write_text("word " * 50, encoding="utf-8")
        try:
            sim.find_similar([str(a), str(a)], threshold=0.8)
            raise AssertionError("expected SimilarityUnavailable")
        except sim.SimilarityUnavailable as e:
            assert "numpy could not be loaded" in str(e) and str(tmp_path) not in str(e)
    finally:
        sys.meta_path.remove(finder); sys.modules.update(saved)


def test_importing_the_similarity_module_does_not_load_numpy():
    """Lazy loading: importing app.core.similarity must not need numpy/scikit-learn. numpy is made unimportable first, so
    the result does not depend on what the interpreter or the virtual environment loaded at startup (.pth files, sitecustomize)."""
    code = (
        "import sys, importlib.abc\n"
        "for m in [m for m in sys.modules if m == 'numpy' or m.startswith(('numpy.', 'sklearn', 'scipy'))]: del sys.modules[m]\n"
        "class Block(importlib.abc.MetaPathFinder):\n"
        "    def find_spec(self, name, path, target=None):\n"
        "        if name.split('.')[0] in ('numpy', 'sklearn', 'scipy'): raise ImportError('blocked by test: ' + name)\n"
        "sys.meta_path.insert(0, Block())\n"
        "import app.core.similarity\n"
        "bad = [m for m in sys.modules if m.split('.')[0] in ('numpy', 'sklearn', 'scipy')]\n"
        "assert not bad, 'imported at module load: ' + repr(bad[:5])\n"
    )
    import subprocess
    r = subprocess.run([sys.executable, "-c", code], cwd=env.BACKEND, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]
