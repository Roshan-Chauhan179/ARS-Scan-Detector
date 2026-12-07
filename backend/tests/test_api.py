import json, os, re, threading
from pathlib import Path
from sqlalchemy import inspect, select
from app.core.scanner import ScanResult
from app.database import Base
from app.models import File
from tests.conftest import wait

def post_del(env, kind, scan_id, ids, **kw):
    return env.c.post(f"/api/deletion/{kind}", json={"scan_id": scan_id, "file_ids": ids, **kw})

# ---- health and security ----
def test_health(env):
    assert env.c.get("/api/health").json() == {"status": "ok"}

def test_api_documentation_title_is_ars_scan_detector(env):
    assert env.c.get("/openapi.json").json()["info"]["title"] == "ARS Scan Detector API"

def test_rejects_foreign_host_header(env):
    assert env.c.get("/api/health", headers={"Host": "evil.example"}).status_code == 400

def test_rejects_foreign_origin(env):
    r = env.c.post("/api/scans", json={"root_folder": str(env.work)}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == 403

# The application must never delete a user's file outright (only send2trash, after confirmation). The ONE exception is
# removing its own half-written temporary upload file, done by a single function that refuses every other name.
# Nothing else may delete: this still fails for any new deletion call, in any file, and for a second call inside the allowed one.
_DELETE = re.compile(r"os\.(remove|unlink|rmdir)|shutil\.rmtree|\.unlink\(|\.rmdir\(|\bremovedirs\(|\bfrom os import[^\n]*\b(remove|unlink|rmdir)\b")
# Second exception: core/empty_dirs.py removes ONE completely empty folder per call (atomic; the OS refuses a folder with any entry).
_ALLOWED = {Path("utils") / "uploads.py": "discard_partial", Path("core") / "empty_dirs.py": "remove_empty_dir"}

def _func_lines(source: str, name: str) -> range:
    import ast
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return range(n.lineno, n.end_lineno + 1)
    raise AssertionError(f"{name} not found")

def test_no_permanent_delete_calls_in_app_source():
    app_dir = Path(__file__).parent.parent / "app"
    allowed_hits = []
    for p in app_dir.rglob("*.py"):
        text = p.read_text()
        hits = [n for n, line in enumerate(text.splitlines(), 1) if _DELETE.search(line)]
        func = _ALLOWED.get(p.relative_to(app_dir))
        if func:
            allowed_hits = [n for n in hits if n not in _func_lines(text, func)]
            assert not allowed_hits, f"{p}: deletion outside {func}() at lines {allowed_hits}"
            assert len(hits) == 1, f"{p}: {func}() must contain exactly one deletion call, found {len(hits)}"
        else:
            assert not hits, f"{p}: permanent deletion call at lines {hits}"

# ---- scans ----
def test_create_scan_and_results(env, scanned):
    s = scanned.scan
    assert (s["total_files"], s["duplicate_groups"], s["duplicate_files"], s["recoverable_bytes"]) == (3, 1, 1, 4)
    assert env.c.get(f"/api/scans/{s['id']}").json()["scan_status"] == "completed"
    assert env.c.get("/api/scans").json()["total"] == 1

def test_scan_root_validation(env):
    c = env.c
    assert c.post("/api/scans", json={"root_folder": "relative/path"}).status_code == 400
    assert c.post("/api/scans", json={"root_folder": str(env.work / "missing")}).status_code == 400
    assert c.post("/api/scans", json={"root_folder": str(env.work / "a/keep.txt")}).status_code == 400
    assert c.post("/api/scans", json={"root_folder": os.path.abspath(os.sep)}).status_code == 403

def test_scan_body_validation_does_not_echo_input(env):
    r = env.c.post("/api/scans", json={"root_folder": "x", "extensions": ["bad ext!"], "secret": "TOPSECRET"})
    assert r.status_code == 422 and "TOPSECRET" not in r.text

def test_unknown_scan_404(env):
    assert env.c.get("/api/scans/999").status_code == 404

def test_cancel_missing_and_finished(env, scanned):
    assert env.c.post("/api/scans/999/cancel").status_code == 404
    assert env.c.post(f"/api/scans/{scanned.scan['id']}/cancel").status_code == 409

def _blocking_scan(monkeypatch):
    started = threading.Event()
    def fake(roots, recursive=True, extensions=None, excluded=(), cancel=None, on_progress=None, **kwargs):  # kwargs: large_threshold etc.
        started.set(); cancel.wait(10)
        r = ScanResult(); r.cancelled = True; r.errors.append(("x", "interrupted")); return r
    monkeypatch.setattr("app.core.scanner.scan", fake)
    return started

def test_cancel_running_scan(env, monkeypatch):
    started = _blocking_scan(monkeypatch)
    sid = env.c.post("/api/scans", json={"root_folder": str(env.work)}).json()["id"]
    assert started.wait(5)
    assert env.c.post(f"/api/scans/{sid}/cancel").status_code == 202
    assert wait(env.c, sid)["scan_status"] == "cancelled"
    assert env.c.get(f"/api/scans/{sid}/errors").json()[0]["error_message"] == "interrupted"
    assert env.c.get("/api/duplicates", params={"scan_id": sid}).json()["total"] == 0
    # a cancelled scan cannot be used for deletion
    assert post_del(env, "preview", sid, [1]).status_code == 409

def test_progress_sse_for_finished_scan(env, scanned):
    r = env.c.get(f"/api/scans/{scanned.scan['id']}/progress")
    assert r.headers["content-type"].startswith("text/event-stream")
    ev = [json.loads(l[6:]) for l in r.text.splitlines() if l.startswith("data: ")]
    assert ev[-1]["status"] == "completed" and ev[-1]["percent"] == 100.0

# ---- duplicates and dashboard ----
def test_duplicates_list_detail_filter(env, scanned):
    g = scanned.group
    assert g["duplicate_count"] == 2 and g["recoverable_bytes"] == 4
    assert [f["suggested_keep"] for f in g["files"]].count(True) == 1
    d = env.c.get(f"/api/duplicates/{g['id']}").json()
    assert all(f["exists_on_disk"] for f in d["files"])
    assert env.c.get("/api/duplicates", params={"extension": "txt"}).json()["total"] == 1
    assert env.c.get("/api/duplicates", params={"extension": "pdf"}).json()["total"] == 0
    assert env.c.get("/api/duplicates/9999").status_code == 404

def test_duplicates_empty_without_scans(env):
    assert env.c.get("/api/duplicates").json() == {"scan_id": None, "total": 0, "items": []}

def test_dashboard_empty_then_real(env):
    d = env.c.get("/api/dashboard/stats").json()
    assert d["has_data"] is False and d["totals"]["scans"] == 0 and d["recent_scans"] == []
    sid = env.c.post("/api/scans", json={"root_folder": str(env.work)}).json()["id"]; wait(env.c, sid)
    d = env.c.get("/api/dashboard/stats").json()
    assert d["has_data"] and d["latest_scan"]["duplicate_groups"] == 1
    assert d["file_type_distribution"] == [{"extension": ".txt", "file_count": 2, "bytes": 8}]

# ---- deletion ----
def test_preview_and_keep_protection(env, scanned):
    p = post_del(env, "preview", scanned.scan["id"], [scanned.dup]).json()
    assert p["count"] == 1 and p["total_bytes"] == 4
    assert post_del(env, "preview", scanned.scan["id"], [scanned.keep]).status_code == 409
    assert post_del(env, "preview", scanned.scan["id"], [99999]).status_code == 404
    assert env.trashed == []

def test_preview_rejects_path_outside_scope(env, scanned, tmp_path):
    outside = tmp_path / "outside.txt"; outside.write_bytes(b"data")
    with env.app.state.session_factory() as db:  # simulate tampered DB row
        db.get(File, scanned.dup).file_path = str(outside); db.commit()
    r = post_del(env, "preview", scanned.scan["id"], [scanned.dup])
    assert r.status_code == 403 and outside.exists()
    assert post_del(env, "confirm", scanned.scan["id"], [scanned.dup], confirm=True).status_code == 403 and outside.exists()

def test_confirm_requires_explicit_true(env, scanned):
    assert post_del(env, "confirm", scanned.scan["id"], [scanned.dup]).status_code == 422
    assert post_del(env, "confirm", scanned.scan["id"], [scanned.dup], confirm=False).status_code == 400
    assert (env.work / "b/dup.txt").exists() and env.trashed == []

def test_confirm_moves_to_bin_and_updates_state(env, scanned):
    r = post_del(env, "confirm", scanned.scan["id"], [scanned.dup], confirm=True).json()
    assert (r["succeeded"], r["failed"]) == (1, 0) and r["scan"]["recoverable_bytes"] == 0
    assert not (env.work / "b/dup.txt").exists() and (env.work / "a/keep.txt").exists()
    assert len(env.trashed) == 1 and any(env.bin.iterdir())
    h = env.c.get("/api/deletion/history").json()
    assert h["total"] == 1 and h["items"][0]["deletion_status"] == "moved_to_recycle_bin"
    assert env.c.get("/api/duplicates").json()["total"] == 0
    assert env.c.get("/api/dashboard/stats").json()["totals"]["files_moved_to_recycle_bin"] == 1

def test_confirm_skips_file_changed_after_scan(env, scanned):
    (env.work / "b/dup.txt").write_bytes(b"edited")
    r = post_del(env, "confirm", scanned.scan["id"], [scanned.dup], confirm=True).json()
    assert r["failed"] == 1 and "changed" in r["results"][0]["message"]
    assert (env.work / "b/dup.txt").exists() and env.trashed == []
    assert env.c.get("/api/deletion/history").json()["items"][0]["deletion_status"] == "failed"

def test_confirm_reports_locked_file(env, scanned):
    def locked(p): raise PermissionError(13, "file is locked")
    env.app.state.trash = locked
    r = post_del(env, "confirm", scanned.scan["id"], [scanned.dup], confirm=True).json()
    assert r["failed"] == 1 and (env.work / "b/dup.txt").exists()
    assert env.c.get("/api/duplicates").json()["total"] == 1  # group unchanged after failure

def test_confirm_file_from_other_scan_rejected(env, scanned):
    sid2 = env.c.post("/api/scans", json={"root_folder": str(env.work / "a")}).json()["id"]; wait(env.c, sid2)
    assert post_del(env, "confirm", sid2, [scanned.dup], confirm=True).status_code in (404, 409)
    assert (env.work / "b/dup.txt").exists()

# ---- settings and history ----
def test_settings_defaults_update_persist_validate(env):
    assert env.c.get("/api/settings").json()["theme"] == "system"
    r = env.c.put("/api/settings", json={"theme": "dark", "default_extensions": ["PDF", ".docx"]}).json()
    assert r["theme"] == "dark" and r["default_extensions"] == ["pdf", ".docx"] and r["default_recursive"] is True
    assert env.c.get("/api/settings").json()["theme"] == "dark"
    assert env.c.put("/api/settings", json={"theme": "neon"}).status_code == 422
    assert env.c.put("/api/settings", json={"unknown": 1}).status_code == 422

def test_clear_history_requires_confirm_and_keeps_files(env, scanned):
    assert env.c.delete("/api/history").status_code == 400
    assert env.c.delete("/api/history", params={"confirm": "true"}).json() == {"deleted_scans": 1}
    assert env.c.get("/api/scans").json()["total"] == 0 and env.c.get("/api/deletion/history").json()["total"] == 0
    assert (env.work / "b/dup.txt").exists()

def test_clear_history_blocked_while_running(env, monkeypatch):
    started = _blocking_scan(monkeypatch)
    sid = env.c.post("/api/scans", json={"root_folder": str(env.work)}).json()["id"]; assert started.wait(5)
    assert env.c.delete("/api/history", params={"confirm": "true"}).status_code == 409
    env.c.post(f"/api/scans/{sid}/cancel"); wait(env.c, sid)

def test_api_token_enforced_when_configured(tmp_path):
    from fastapi.testclient import TestClient
    from app.config import Config
    from app.main import create_app
    app = create_app(Config(database_url=f"sqlite:///{tmp_path/'x.db'}", api_token="s3cret"), auto_create=True)
    with TestClient(app, base_url="http://localhost") as c:
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/settings").status_code == 401
        assert c.get("/api/settings", headers={"X-SmartScan-Token": "s3cret"}).status_code == 200

# ---- migrations ----
def test_alembic_schema_matches_models_and_cascades(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config as AC
    from sqlalchemy import create_engine, text
    import app.models  # noqa
    url = f"sqlite:///{tmp_path / 'm.db'}"
    monkeypatch.setenv("SMARTSCAN_DB_URL", url)
    root = Path(__file__).parent.parent
    cfg = AC(str(root / "alembic.ini")); cfg.set_main_option("script_location", str(root / "migrations"))
    command.upgrade(cfg, "head")
    insp = inspect(create_engine(url))
    for name, table in Base.metadata.tables.items():
        assert {c["name"] for c in insp.get_columns(name)} == {c.name for c in table.columns}, name
        assert {i["name"] for i in insp.get_indexes(name) if i["name"].startswith("ix_")} == \
               {i.name for i in table.indexes}, name
    command.downgrade(cfg, "base")
    assert "scans" not in inspect(create_engine(url)).get_table_names()
