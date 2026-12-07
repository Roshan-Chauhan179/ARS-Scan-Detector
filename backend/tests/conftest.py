import os, shutil, time
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from app.config import Config
from app.main import create_app

@pytest.fixture
def env(tmp_path):
    bin_dir = tmp_path / "bin"; bin_dir.mkdir()
    trashed = []
    def fake_trash(p):  # stands in for send2trash: moves, never deletes
        shutil.move(p, str(bin_dir / f"{len(trashed)}_{os.path.basename(p)}")); trashed.append(p)
    work = tmp_path / "work"
    for rel, data in (("a/keep.txt", b"data"), ("b/dup.txt", b"data"), ("c/unique.txt", b"other-content")):
        f = work / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(data)
    os.utime(work / "a/keep.txt", (1000, 1000))  # oldest -> suggested keep
    app = create_app(Config(database_url=f"sqlite:///{tmp_path / 't.db'}"), trash=fake_trash, auto_create=True)
    with TestClient(app, base_url="http://localhost") as c:
        yield SimpleNamespace(c=c, app=app, trashed=trashed, work=work, bin=bin_dir)

def wait(c, sid, timeout=10):
    t = time.time()
    while time.time() - t < timeout:
        s = c.get(f"/api/scans/{sid}").json()
        if s["scan_status"] in ("completed", "cancelled", "failed"):
            return s
        time.sleep(0.05)
    raise AssertionError("scan did not finish")

@pytest.fixture
def scanned(env):
    r = env.c.post("/api/scans", json={"root_folder": str(env.work)})
    assert r.status_code == 202
    scan = wait(env.c, r.json()["id"])
    g = env.c.get("/api/duplicates").json()["items"][0]
    files = {f["filename"]: f["file_id"] for f in g["files"]}
    return SimpleNamespace(scan=scan, group=g, keep=files["keep.txt"], dup=files["dup.txt"])
