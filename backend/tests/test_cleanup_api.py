"""Cleanup API end to end (large / junk / empty). Needs the full backend stack, like the other API tests."""
import os
from tests.conftest import wait

def _scan(env, **opts):
    big = env.work / "big" / "movie.bin"; big.parent.mkdir(parents=True, exist_ok=True); big.write_bytes(b"0" * 2 * 1024 * 1024)
    (env.work / "d").mkdir(exist_ok=True); (env.work / "d" / "Thumbs.db").write_bytes(b"j")
    (env.work / "hollow" / "inner").mkdir(parents=True, exist_ok=True)
    r = env.c.post("/api/scans", json={"root_folder": str(env.work), "large_file_mb": 1, **opts})
    assert r.status_code == 202, r.text
    return wait(env.c, r.json()["id"])

def _items(env, kind, **q):
    r = env.c.get("/api/cleanup/items", params={"kind": kind, **q}); assert r.status_code == 200, r.text
    return r.json()

def test_summary_and_lists(env):
    s = _scan(env)
    sm = env.c.get("/api/cleanup/summary").json()
    assert sm["scan_id"] == s["id"] and sm["large"]["count"] == 1 and sm["junk"]["count"] == 1 and sm["empty_folder"]["count"] == 1
    assert sm["large_threshold_bytes"] == 1024 * 1024
    assert _items(env, "large")["items"][0]["filename"] == "movie.bin"
    assert _items(env, "empty_folder")["items"][0]["filename"] == "hollow"
    assert _items(env, "junk", q="thumbs")["total"] == 1 and _items(env, "junk", q="zzz")["total"] == 0
    assert env.c.get("/api/cleanup/items", params={"kind": "bogus"}).status_code == 422

def test_no_data_is_empty_not_error(env):
    assert env.c.get("/api/cleanup/summary").json()["has_data"] is False
    assert _items(env, "large")["items"] == []

def test_preview_never_touches_disk_and_confirm_is_required(env):
    _scan(env); it = _items(env, "junk")["items"][0]
    p = env.c.post("/api/cleanup/preview", json={"scan_id": env.c.get("/api/scans").json()["items"][0]["id"], "item_ids": [it["id"]]}).json()
    assert p["will_move"] == 1 and os.path.exists(it["path"])
    sid = p["scan_id"]
    assert env.c.post("/api/cleanup/confirm", json={"scan_id": sid, "item_ids": [it["id"]], "confirm": False}).status_code == 400
    assert env.c.post("/api/cleanup/confirm", json={"scan_id": sid, "item_ids": [it["id"]]}).status_code == 422
    assert os.path.exists(it["path"]) and not env.trashed

def test_confirm_moves_to_trash_records_and_removes_row(env):
    s = _scan(env); it = _items(env, "junk")["items"][0]
    r = env.c.post("/api/cleanup/confirm", json={"scan_id": s["id"], "item_ids": [it["id"]], "confirm": True}).json()
    assert r["succeeded"] == 1 and not os.path.exists(it["path"]) and env.trashed == [it["path"]]
    assert _items(env, "junk")["total"] == 0
    hist = env.c.get("/api/deletion/history").json()["items"]
    assert hist[0]["file_path"] == it["path"] and hist[0]["deletion_status"] == "moved_to_recycle_bin"

def test_changed_file_is_skipped(env):
    s = _scan(env); it = _items(env, "junk")["items"][0]
    with open(it["path"], "ab") as f: f.write(b"edited")
    p = env.c.post("/api/cleanup/preview", json={"scan_id": s["id"], "item_ids": [it["id"]]}).json()
    assert p["will_move"] == 0 and "changed" in p["items"][0]["problem"]
    r = env.c.post("/api/cleanup/confirm", json={"scan_id": s["id"], "item_ids": [it["id"]], "confirm": True}).json()
    assert r["failed"] == 1 and os.path.exists(it["path"]) and not env.trashed

def test_folder_that_gained_a_file_is_not_removed(env):
    s = _scan(env); it = _items(env, "empty_folder")["items"][0]
    (env.work / "hollow" / "inner" / "new.txt").write_text("hi")
    r = env.c.post("/api/cleanup/confirm", json={"scan_id": s["id"], "item_ids": [it["id"]], "confirm": True}).json()
    assert r["failed"] == 1 and (env.work / "hollow").exists()

def test_items_of_other_scans_and_unknown_ids_rejected(env):
    s = _scan(env)
    assert env.c.post("/api/cleanup/preview", json={"scan_id": s["id"], "item_ids": [99999]}).status_code == 404
    assert env.c.post("/api/cleanup/preview", json={"scan_id": 99999, "item_ids": [1]}).status_code == 404
    assert env.c.post("/api/cleanup/preview", json={"scan_id": s["id"], "item_ids": [1, 1]}).status_code == 422

def test_large_file_in_duplicate_group_keeps_groups_consistent(env):
    (env.work / "x").mkdir(exist_ok=True)
    for n in ("one.bin", "two.bin"): (env.work / "x" / n).write_bytes(b"9" * 1100 * 1024)
    s = env.c.post("/api/scans", json={"root_folder": str(env.work), "large_file_mb": 1}).json(); s = wait(env.c, s["id"])
    assert s["duplicate_groups"] == 2
    ids = {i["filename"]: i["id"] for i in _items(env, "large")["items"]}
    r = env.c.post("/api/cleanup/confirm", json={"scan_id": s["id"], "item_ids": [ids["two.bin"]], "confirm": True}).json()
    assert r["succeeded"] == 1
    assert env.c.get(f"/api/scans/{s['id']}").json()["duplicate_groups"] == 1  # the pair is no longer a duplicate group
