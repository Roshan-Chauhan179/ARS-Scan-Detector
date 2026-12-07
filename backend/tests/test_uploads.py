"""Upload staging: naming/policy (pure) and the API (needs the full backend stack, like the other API tests)."""
import os, time
import pytest
from app.utils import uploads as pol

# ---- policy: runs without FastAPI ----
@pytest.mark.parametrize("raw,expected", [
    ("report.pdf", "report.pdf"), ("C:\\Users\\me\\Docs\\a.txt", "a.txt"), ("../../etc/passwd", "passwd"),
    ("a/b/c.txt", "c.txt"), ('we<ir>d:"n|a?m*e.txt', "we_ir_d__n_a_m_e.txt"), ("  spaced.txt  ", "spaced.txt"), ("dots...", "dots")])
def test_clean_name(raw, expected):
    assert pol.clean_name(raw) == expected

@pytest.mark.parametrize("raw", ["", "   ", ".", "..", "../", "CON", "con.txt", "NUL.tar.gz", "lpt1", None, 5])
def test_clean_name_rejects(raw):
    with pytest.raises(ValueError):
        pol.clean_name(raw)

def test_long_names_keep_their_extension():
    n = pol.clean_name("x" * 400 + ".docx")
    assert len(n) <= pol.MAX_NAME and n.endswith(".docx")

@pytest.mark.parametrize("name,blocked", [("a.exe", True), ("A.EXE", True), ("s.ps1", True), ("x.dll", True), ("a.txt", False), ("a.pdf", False), ("exe", False)])
def test_blocked_extensions(name, blocked):
    assert (pol.blocked_reason(name) is not None) is blocked

def test_free_name_never_overwrites(tmp_path):
    (tmp_path / "a.txt").write_text("1"); (tmp_path / "a (2).txt").write_text("2")
    assert pol.free_name(str(tmp_path), "a.txt") == "a (3).txt" and pol.free_name(str(tmp_path), "b.txt") == "b.txt"

def test_batch_id_pattern():
    assert pol.BATCH_ID.match("a" * 32) and not pol.BATCH_ID.match("../" + "a" * 29) and not pol.BATCH_ID.match("A" * 32)

# ---- API ----
@pytest.fixture
def up(tmp_path):
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    from app.config import Config
    from app.main import create_app
    cfg = Config(database_url=f"sqlite:///{tmp_path / 'u.db'}", upload_dir=str(tmp_path / "staging"),
                 max_upload_file_bytes=64 * 1024, max_upload_files=3, max_upload_total_bytes=100 * 1024)
    app = create_app(cfg, auto_create=True)
    with TestClient(app, base_url="http://localhost") as c:
        b = c.post("/api/uploads/batches"); assert b.status_code == 201
        yield SimpleNamespace(c=c, batch=b.json()["batch_id"], folder=b.json()["folder"], root=tmp_path / "staging")

def put(up, name, data, batch=None):
    return up.c.put(f"/api/uploads/batches/{batch or up.batch}/files", params={"name": name}, content=data,
                    headers={"Content-Type": "application/octet-stream"})

def test_limits_endpoint(up):
    j = up.c.get("/api/uploads/limits").json()
    assert j["max_file_bytes"] == 64 * 1024 and j["max_files"] == 3 and ".exe" in j["blocked_extensions"]

def test_upload_stores_copy_and_returns_final_name(up):
    r = put(up, "a.txt", b"hello"); assert r.status_code == 200 and r.json() == {"name": "a.txt", "size": 5}
    assert (up.root / up.batch / "a.txt").read_bytes() == b"hello"
    assert put(up, "a.txt", b"second").json()["name"] == "a (2).txt"  # never overwrites

def test_path_in_name_cannot_escape_batch_folder(up):
    r = put(up, "../../evil.txt", b"x"); assert r.status_code == 200 and r.json()["name"] == "evil.txt"
    assert not (up.root / "evil.txt").exists() and (up.root / up.batch / "evil.txt").exists()

def test_rejections(up):
    assert put(up, "run.exe", b"MZ").status_code == 415
    assert put(up, "empty.txt", b"").status_code == 400
    assert put(up, "CON.txt", b"x").status_code == 400
    assert put(up, "big.bin", b"0" * (64 * 1024 + 1)).status_code == 413
    assert not [p for p in (up.root / up.batch).iterdir()], "failed uploads must leave nothing behind"
    assert put(up, "a.txt", b"x", batch="../" + "a" * 29).status_code in (400, 404)
    assert put(up, "a.txt", b"x", batch="f" * 32).status_code == 404

def test_file_count_and_total_limits(up):
    for i in range(3): assert put(up, f"f{i}.txt", b"x" * 10).status_code == 200
    assert put(up, "f4.txt", b"x").status_code == 409

def test_total_size_limit(up):
    assert put(up, "a.bin", b"0" * 60 * 1024).status_code == 200
    assert put(up, "b.bin", b"0" * 50 * 1024).status_code == 413

def test_uploaded_files_go_through_the_normal_scan_and_find_duplicates(up):
    put(up, "one.txt", b"same content here"); put(up, "two.txt", b"same content here"); put(up, "other.txt", b"different")
    r = up.c.post("/api/scans", json={"root_folders": [up.folder]}); assert r.status_code == 202, r.text
    t = time.time()
    while time.time() - t < 10:
        s = up.c.get(f"/api/scans/{r.json()['id']}").json()
        if s["scan_status"] != "running": break
        time.sleep(0.05)
    assert s["scan_status"] == "completed" and s["total_files"] == 3 and s["duplicate_groups"] == 1
    g = up.c.get("/api/duplicates").json()["items"][0]
    assert sorted(f["filename"] for f in g["files"]) == ["one.txt", "two.txt"]

def test_token_is_still_enforced_on_uploads(tmp_path):
    from fastapi.testclient import TestClient
    from app.config import Config
    from app.main import create_app
    app = create_app(Config(database_url=f"sqlite:///{tmp_path/'t.db'}", upload_dir=str(tmp_path / "s"), api_token="tok"), auto_create=True)
    with TestClient(app, base_url="http://localhost") as c:
        assert c.post("/api/uploads/batches").status_code == 401
        assert c.post("/api/uploads/batches", headers={"X-SmartScan-Token": "tok"}).status_code == 201

# ---- temporary-file cleanup safety (added with the discard_partial fix) ----
def _leftovers(up):
    return [p.name for p in (up.root / up.batch).iterdir() if p.name.startswith(".part-")]

def test_failed_uploads_leave_no_partial_file_and_original_files_are_untouched(up):
    original = up.root.parent / "my-original.docx"          # a "user file" outside the staging workspace
    original.write_bytes(b"USER DATA - MUST SURVIVE")
    assert put(up, "big.bin", b"0" * (64 * 1024 + 1)).status_code == 413     # too large, aborted mid-stream
    assert put(up, "empty.txt", b"").status_code == 400                      # empty
    assert put(up, "../../my-original.docx", b"replacement").status_code == 200  # hostile name: stays inside the batch
    assert _leftovers(up) == []
    assert original.read_bytes() == b"USER DATA - MUST SURVIVE"               # never modified or removed
    assert (up.root / up.batch / "my-original.docx").read_bytes() == b"replacement"

def test_successful_upload_leaves_no_partial_file(up):
    assert put(up, "a.txt", b"hello").status_code == 200
    assert _leftovers(up) == []

def test_cleanup_does_not_remove_other_files_in_the_batch(up):
    assert put(up, "keep.txt", b"keep").status_code == 200
    assert put(up, "big.bin", b"0" * (64 * 1024 + 1)).status_code == 413
    assert (up.root / up.batch / "keep.txt").read_bytes() == b"keep"

def test_batch_id_with_trailing_newline_is_rejected_as_invalid(up):
    r = up.c.put(f"/api/uploads/batches/{'a' * 32}%0A/files", params={"name": "a.txt"}, content=b"x",
                 headers={"Content-Type": "application/octet-stream"})
    assert r.status_code == 400
