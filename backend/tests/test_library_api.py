"""API for cross-folder duplicate detection. Needs the full backend stack (fastapi, sqlalchemy), like the other API tests."""
import os, time
import pytest
from fastapi.testclient import TestClient
from app.config import Config
from app.main import create_app

DATA = os.urandom(4096)

@pytest.fixture
def lib(tmp_path, monkeypatch):
    monkeypatch.setenv("SMARTSCAN_DATA_DIR", str(tmp_path / "appdata"))
    work = tmp_path / "laptop"
    for rel, d in (("r.s/photo001.jpg", DATA), ("r.s/notes.txt", b"only here"), ("r.a/IMG_123.jpg", DATA), ("r.a/other.txt", b"different")):
        p = work / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(d)
    app = create_app(Config(database_url=f"sqlite:///{tmp_path / 'l.db'}", upload_dir=str(tmp_path / "staging")), auto_create=True)
    with TestClient(app, base_url="http://localhost") as c:
        yield c, work

def wait_idle(c):
    for _ in range(200):
        s = c.get("/api/library/status").json()
        if s["status"] != "running": return s
        time.sleep(0.05)
    raise AssertionError("indexing did not finish")

def test_authorization_is_required(lib):
    c, work = lib
    assert c.post("/api/library/folders", json={"path": str(work / "r.s")}).status_code == 400
    assert c.post("/api/library/folders", json={"path": str(work / "r.s"), "authorize": False}).status_code == 400
    assert c.get("/api/library/folders").json()["items"] == []
    assert c.post("/api/library/index").status_code == 400  # nothing authorized, nothing scanned

def test_rs_and_ra_identical_files_different_names(lib):
    c, work = lib
    ids = [c.post("/api/library/folders", json={"path": str(work / n), "authorize": True}).json()["id"] for n in ("r.s", "r.a")]
    assert c.post("/api/library/index").status_code == 202
    assert wait_idle(c)["status"] == "completed"
    m = c.get(f"/api/library/folders/{ids[0]}/matches").json()
    assert m["total"] == 1 and m["compared_folders"] == 1
    g = m["items"][0]
    assert g["source_files"][0]["filename"] == "photo001.jpg" and g["other_files"][0]["filename"] == "IMG_123.jpg"
    assert g["message"] == "Duplicate Found: Same photo exists in another folder r.a."

def test_relative_and_system_paths_are_refused(lib):
    c, _ = lib
    assert c.post("/api/library/folders", json={"path": "relative/dir", "authorize": True}).status_code == 400
    assert c.post("/api/library/folders", json={"path": "/etc", "authorize": True}).status_code in (400, 403)

def test_forget_folder_keeps_files(lib):
    c, work = lib
    fid = c.post("/api/library/folders", json={"path": str(work / "r.a"), "authorize": True}).json()["id"]
    assert c.delete(f"/api/library/folders/{fid}").status_code == 200 and c.delete(f"/api/library/folders/{fid}").status_code == 404
    assert (work / "r.a" / "IMG_123.jpg").read_bytes() == DATA

def test_uploaded_file_is_matched_and_not_indexed(lib):
    c, work = lib
    fid = c.post("/api/library/folders", json={"path": str(work / "r.a"), "authorize": True}).json()["id"]
    c.post("/api/library/index"); wait_idle(c)
    b = c.post("/api/uploads/batches").json()["batch_id"]
    assert c.put(f"/api/uploads/batches/{b}/files?name=holiday.jpg", content=DATA).status_code == 200
    r = c.post("/api/library/check-upload", json={"batch_id": b}).json()
    assert r["total"] == 1 and r["groups"][0]["other_files"][0]["filename"] == "IMG_123.jpg"
    assert c.get("/api/library/folders").json()["items"][0]["file_count"] == 2
    assert c.post("/api/library/check-upload", json={"batch_id": "0" * 32}).status_code == 404

def test_matches_unknown_folder(lib):
    assert lib[0].get("/api/library/folders/999/matches").status_code == 404
