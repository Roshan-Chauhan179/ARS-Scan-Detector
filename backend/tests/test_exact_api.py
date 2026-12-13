"""API-level tests for exact-duplicate scanning of files and folders, siblings, repeated scans and safe deletion.
Needs the full backend dependencies (FastAPI, SQLAlchemy); see conftest.py."""
import os
from tests.conftest import wait


def mk(p, data):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return str(p)


def run(c, **body):
    r = c.post("/api/scans", json=body)
    assert r.status_code == 202, r.text
    return wait(c, r.json()["id"])


def test_scan_individual_files_and_folders_mixed(env, tmp_path):
    a = mk(tmp_path / "loose" / "a.png", b"same"); b = mk(tmp_path / "loose2" / "b.jpg", b"same")
    mk(tmp_path / "loose" / "unselected.png", b"same")
    folder_copy = mk(tmp_path / "folder" / "sub" / "c.bin", b"same")
    s = run(env.c, files=[a, b], root_folders=[str(tmp_path / "folder")])
    assert s["scan_status"] == "completed" and s["total_files"] == 3
    g = env.c.get(f"/api/duplicates?scan_id={s['id']}").json()["items"]
    assert len(g) == 1 and sorted(f["file_path"] for f in g[0]["files"]) == sorted([a, b, folder_copy])


def test_files_only_request_is_accepted_and_bad_file_rejected_with_clear_message(env, tmp_path):
    ok = mk(tmp_path / "ok.txt", b"x")
    assert env.c.post("/api/scans", json={"files": [ok]}).status_code == 202
    r = env.c.post("/api/scans", json={"files": [str(tmp_path / "missing.txt")]})
    assert r.status_code == 400 and "Not an existing file" in r.text
    assert env.c.post("/api/scans", json={"files": [str(tmp_path)]}).status_code == 400  # a folder is not a file
    assert env.c.post("/api/scans", json={}).status_code == 422


def test_unreadable_selection_gives_permission_error(env, tmp_path, monkeypatch):
    d = tmp_path / "d"; d.mkdir()
    monkeypatch.setattr(os, "access", lambda *a, **k: False)
    r = env.c.post("/api/scans", json={"root_folder": str(d)})
    assert r.status_code == 403 and "Permission denied" in r.text


def test_sibling_folders_endpoint(env, tmp_path):
    # Use a dedicated parent.  Some runners add their own helper directories
    # beneath tmp_path, and those are legitimate siblings the API must list.
    root = tmp_path / "siblings"; root.mkdir()
    for n in ("Project-A", "Backup-2026", "Personal-Data"): (root / n).mkdir()
    r = env.c.get("/api/local/siblings", params={"path": str(root / "Project-A")})
    assert r.status_code == 200
    assert [s["name"] for s in r.json()["siblings"]] == ["Backup-2026", "Personal-Data"]
    assert env.c.get("/api/local/siblings", params={"path": "relative"}).status_code == 400


def test_repeated_scans_do_not_pile_up_detail_rows(env):
    s1 = run(env.c, root_folder=str(env.work)); s2 = run(env.c, root_folder=str(env.work)); s3 = run(env.c, root_folder=str(env.work))
    assert env.c.get(f"/api/duplicates?scan_id={s3['id']}").json()["total"] == 1
    assert env.c.get(f"/api/duplicates?scan_id={s1['id']}").json()["total"] == 0   # superseded detail rows pruned
    assert env.c.get(f"/api/duplicates?scan_id={s2['id']}").json()["total"] == 0
    hist = env.c.get("/api/scans").json()
    assert hist["total"] == 3 and all(i["duplicate_groups"] == 1 for i in hist["items"])  # history rows keep their counts


def test_different_targets_keep_their_own_results(env, tmp_path):
    other = tmp_path / "other"; mk(other / "1.txt", b"zz"); mk(other / "2.txt", b"zz")
    s1 = run(env.c, root_folder=str(env.work)); s2 = run(env.c, root_folder=str(other))
    assert env.c.get(f"/api/duplicates?scan_id={s1['id']}").json()["total"] == 1
    assert env.c.get(f"/api/duplicates?scan_id={s2['id']}").json()["total"] == 1


def test_delete_refuses_when_other_copy_vanished(env, scanned):
    os.remove(env.work / "a/keep.txt")  # the suggested keep disappears after the scan
    r = env.c.post("/api/deletion/confirm", json={"scan_id": scanned.scan["id"], "file_ids": [scanned.dup], "confirm": True})
    assert r.status_code == 200 and r.json()["succeeded"] == 0 and r.json()["failed"] == 1
    assert (env.work / "b/dup.txt").exists() and env.trashed == []


def test_duplicate_groups_expose_everything_the_ui_shows(env, scanned):
    g = env.c.get("/api/duplicates").json()["items"][0]
    assert g["duplicate_count"] == 2 and len(g["sha256_hash"]) == 64
    for f in g["files"]:
        assert f["file_path"] and f["filename"] and f["file_size"] == 4 and f["sha256_hash"] == g["sha256_hash"]

