"""Empty-folder deletion over HTTP. Temporary folders only. Needs the full backend stack (FastAPI, SQLAlchemy)."""
import os
from tests.conftest import wait

URL = "/api/cleanup/empty-folders"

def _setup(env):
    for n in ("empty1", "empty2", "nest/inner"): (env.work / n).mkdir(parents=True, exist_ok=True)
    (env.work / "stays").mkdir(exist_ok=True)
    r = env.c.post("/api/scans", json={"root_folder": str(env.work)}); assert r.status_code == 202, r.text
    scan = wait(env.c, r.json()["id"])
    items = env.c.get("/api/cleanup/items", params={"kind": "empty_folder", "limit": 200}).json()["items"]
    return scan, {os.path.basename(i["path"]): i for i in items}

def _body(scan, items, names, **extra):
    return {"scan_id": scan["id"], "item_ids": [items[n]["id"] for n in names], **extra}

def test_preview_is_read_only_and_reports_each_folder(env):
    scan, items = _setup(env)
    r = env.c.post(f"{URL}/preview", json=_body(scan, items, ["empty1", "nest"]))
    assert r.status_code == 200
    by = {os.path.basename(i["path"]): i for i in r.json()["items"]}
    assert by["empty1"]["status"] == "ready" and by["nest"]["status"] == "skipped"   # nest holds a subfolder
    assert (env.work / "empty1").is_dir()

def test_confirm_is_required_and_cancel_deletes_nothing(env):
    scan, items = _setup(env)
    assert env.c.post(f"{URL}/delete", json=_body(scan, items, ["empty1"], confirm=False)).status_code == 400
    assert env.c.post(f"{URL}/delete", json=_body(scan, items, ["empty1"])).status_code == 422
    assert (env.work / "empty1").is_dir()

def test_really_deletes_empty_folders_and_reports_structured_results(env):
    scan, items = _setup(env)
    r = env.c.post(f"{URL}/delete", json=_body(scan, items, ["empty1", "empty2", "nest"], confirm=True))
    assert r.status_code == 200, r.text
    j = r.json()
    assert (j["processed"], j["deleted"], j["skipped"], j["failed"]) == (3, 2, 1, 0)
    assert not (env.work / "empty1").exists() and not (env.work / "empty2").exists()      # really gone from disk
    assert (env.work / "nest" / "inner").is_dir() and env.work.is_dir()                  # nothing recursive, parents stay
    assert (env.work / "a" / "keep.txt").read_bytes() == b"data"                         # files untouched
    left = {os.path.basename(i["path"]) for i in env.c.get("/api/cleanup/items", params={"kind": "empty_folder"}).json()["items"]}
    assert "empty1" not in left and "empty2" not in left and "nest" in left              # list refreshes server-side

def test_folder_that_became_non_empty_is_skipped(env):
    scan, items = _setup(env)
    (env.work / "empty1" / "late.txt").write_bytes(b"new")
    j = env.c.post(f"{URL}/delete", json=_body(scan, items, ["empty1", "empty2"], confirm=True)).json()
    assert (j["deleted"], j["skipped"]) == (1, 1) and (env.work / "empty1" / "late.txt").read_bytes() == b"new"

def test_already_removed_folder_is_skipped_not_an_error(env):
    scan, items = _setup(env)
    (env.work / "empty1").rmdir()
    j = env.c.post(f"{URL}/delete", json=_body(scan, items, ["empty1"], confirm=True)).json()
    assert j["skipped"] == 1 and j["results"][0]["message"] == "no longer exists"

def test_client_cannot_name_paths_or_use_other_kinds(env):
    scan, items = _setup(env)
    victim = env.work / "stays"
    assert env.c.post(f"{URL}/delete", json={"scan_id": scan["id"], "item_ids": [1], "paths": [str(victim)], "confirm": True}).status_code == 422
    assert victim.is_dir()
    assert env.c.post(f"{URL}/delete", json={"scan_id": scan["id"], "item_ids": [999999], "confirm": True}).status_code == 404

def test_deletion_is_recorded_in_history(env):
    scan, items = _setup(env)
    env.c.post(f"{URL}/delete", json=_body(scan, items, ["empty1"], confirm=True))
    h = env.c.get("/api/deletion/history").json()["items"]
    assert any(x["deletion_status"] == "empty_folder_deleted" and x["file_path"].endswith("empty1") for x in h)
