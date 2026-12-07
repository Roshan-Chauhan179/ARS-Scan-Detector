"""API tests for multi-folder scans, analytics and similarity.
STATUS: written without being able to execute them (fastapi/sqlalchemy were not installable when written)."""
import time
from types import SimpleNamespace
import pytest
from tests.conftest import wait

TEXT = ("The quarterly budget review covers marketing spend, engineering headcount, cloud hosting costs, office leases "
        "and travel. Finance recommends reducing vendor contracts while protecting research funding. Approval from the "
        "board is expected before the end of the fiscal year and all departments must comply. ")
OTHER = ("Preheat the oven and whisk the eggs with sugar until pale. Fold in the flour gently, add vanilla and a pinch "
         "of salt, then bake the sponge until golden. Let it cool before spreading jam and whipped cream between layers. ")


def wait_run(c, rid, timeout=15):
    t = time.time()
    while time.time() - t < timeout:
        r = c.get(f"/api/similarity/{rid}").json()
        if r["status"] != "running":
            return r
        time.sleep(0.05)
    raise AssertionError("similarity run did not finish")


@pytest.fixture
def two_roots(env, tmp_path):
    r1, r2 = tmp_path / "root1", tmp_path / "root2"
    for root, name in ((r1, "orig.txt"), (r2, "copy.txt")):
        root.mkdir(); (root / name).write_bytes(b"identical-bytes-in-both")
    (r2 / "solo.log").write_bytes(b"unique")
    return SimpleNamespace(r1=r1, r2=r2)


# ---- multiple folders ----
def test_scan_two_folders_finds_cross_folder_duplicates(env, two_roots):
    r = env.c.post("/api/scans", json={"root_folders": [str(two_roots.r1), str(two_roots.r2)]})
    assert r.status_code == 202 and r.json()["root_folders"] == [str(two_roots.r1), str(two_roots.r2)]
    s = wait(env.c, r.json()["id"])
    assert s["scan_status"] == "completed" and s["total_files"] == 3 and s["duplicate_groups"] == 1
    assert s["total_bytes"] == 2 * len(b"identical-bytes-in-both") + len(b"unique")


def test_legacy_single_root_field_still_works(env):
    r = env.c.post("/api/scans", json={"root_folder": str(env.work)})
    assert r.status_code == 202 and r.json()["root_folders"] == [str(env.work)]


def test_one_bad_folder_rejects_whole_request_and_creates_no_scan(env, two_roots):
    before = env.c.get("/api/scans").json()["total"]
    r = env.c.post("/api/scans", json={"root_folders": [str(two_roots.r1), str(two_roots.r1 / "missing")]})
    assert r.status_code == 400
    assert env.c.get("/api/scans").json()["total"] == before


def test_request_needs_at_least_one_folder(env):
    assert env.c.post("/api/scans", json={}).status_code == 422
    assert env.c.post("/api/scans", json={"root_folders": []}).status_code == 422


def test_nested_folder_is_not_scanned_twice(env, tmp_path):
    (tmp_path / "top" / "sub").mkdir(parents=True); (tmp_path / "top" / "sub" / "f.txt").write_bytes(b"x")
    sid = env.c.post("/api/scans", json={"root_folders": [str(tmp_path / "top"), str(tmp_path / "top" / "sub")]}).json()["id"]
    s = wait(env.c, sid)
    assert s["total_files"] == 1 and s["duplicate_groups"] == 0


def test_deletion_allowed_in_any_scanned_folder_and_files_go_to_bin(env, two_roots):
    sid = env.c.post("/api/scans", json={"root_folders": [str(two_roots.r1), str(two_roots.r2)]}).json()["id"]; wait(env.c, sid)
    g = env.c.get("/api/duplicates").json()["items"][0]
    victim = next(f for f in g["files"] if not f["suggested_keep"])
    r = env.c.post("/api/deletion/confirm", json={"scan_id": sid, "file_ids": [victim["file_id"]], "confirm": True})
    assert r.status_code == 200 and r.json()["succeeded"] == 1 and len(env.trashed) == 1


# ---- analytics ----
def test_analytics_empty_state_has_no_fake_numbers(env):
    assert env.c.get("/api/analytics/overview").json()["has_data"] is False
    assert env.c.get("/api/analytics/file-types").json() == {"has_data": False, "scan_id": None, "available": False, "items": []}
    assert env.c.get("/api/analytics/history").json() == {"items": []}


def test_analytics_overview_types_history_match_real_scan(env):
    sid = env.c.post("/api/scans", json={"root_folder": str(env.work)}).json()["id"]; wait(env.c, sid)
    o = env.c.get("/api/analytics/overview").json()
    assert o["has_data"] and o["totals"]["files"] == 3 and o["totals"]["bytes"] == 4 + 4 + len(b"other-content")
    assert o["totals"]["duplicate_groups"] == 1 and o["totals"]["duplicate_files"] == 1 and o["totals"]["recoverable_bytes"] == 4
    ft = env.c.get("/api/analytics/file-types").json()
    assert ft["available"] and len(ft["items"]) == 1 and ft["items"][0]["extension"] == ".txt"
    assert ft["items"][0]["file_count"] == 3 and ft["items"][0]["duplicate_extra_files"] == 1  # unique files are counted too
    h = env.c.get("/api/analytics/history").json()["items"]
    assert len(h) == 1 and h[0]["scan_id"] == sid and h[0]["files"] == 3
    assert env.c.get("/api/analytics/overview", params={"scan_id": 9999}).status_code == 404


def test_dashboard_keeps_old_keys_and_adds_new_ones(env):
    sid = env.c.post("/api/scans", json={"root_folder": str(env.work)}).json()["id"]; wait(env.c, sid)
    d = env.c.get("/api/dashboard/stats").json()
    assert {"has_data", "latest_scan", "recent_scans", "file_type_distribution", "totals"} <= set(d)
    assert d["storage_by_type"][0]["extension"] == ".txt" and d["storage_by_type"][0]["file_count"] == 3
    assert sum(x["scans"] for x in d["scan_activity"]) == 1
    assert set(d["recent_activity"]) == {"deletions", "similarity_runs"}


# ---- similarity ----
@pytest.fixture
def docs(env, tmp_path):
    root = tmp_path / "docs"; root.mkdir()
    (root / "a.txt").write_text(TEXT); (root / "b.txt").write_text(TEXT + "An addendum about parking permits.")
    (root / "c.txt").write_text(OTHER); (root / "tiny.txt").write_text("too short")
    sid = env.c.post("/api/scans", json={"root_folder": str(root)}).json()["id"]; wait(env.c, sid)
    return SimpleNamespace(root=root, scan_id=sid)


def test_similarity_run_is_persisted_and_queryable(env, docs):
    r = env.c.post("/api/similarity", json={"scan_id": docs.scan_id, "threshold": 0.7})
    assert r.status_code == 202
    run = wait_run(env.c, r.json()["id"])
    assert run["status"] == "completed" and run["documents_found"] == 4 and run["documents_compared"] == 3
    assert run["group_count"] == 1 and run["documents_skipped"] == 1
    g = env.c.get(f"/api/similarity/{run['id']}/groups").json()
    assert g["total"] == 1 and {f["filename"] for f in g["items"][0]["files"]} == {"a.txt", "b.txt"}
    assert 0.7 <= g["items"][0]["min_score"] <= 1.0
    sk = env.c.get(f"/api/similarity/{run['id']}/skipped").json()
    assert sk[0]["file_path"].endswith("tiny.txt") and "too little text" in sk[0]["reason"]
    # results survive: a second client call after the run is finished reads from the database
    assert env.c.get("/api/similarity", params={"scan_id": docs.scan_id}).json()["total"] == 1


def test_similarity_group_search_and_score_filter(env, docs):
    rid = env.c.post("/api/similarity", json={"scan_id": docs.scan_id, "threshold": 0.7}).json()["id"]; wait_run(env.c, rid)
    assert env.c.get(f"/api/similarity/{rid}/groups", params={"q": "a.txt"}).json()["total"] == 1
    assert env.c.get(f"/api/similarity/{rid}/groups", params={"q": "zzz"}).json()["total"] == 0
    assert env.c.get(f"/api/similarity/{rid}/groups", params={"q": "%"}).json()["total"] == 0  # wildcard is escaped
    assert env.c.get(f"/api/similarity/{rid}/groups", params={"min_score": 1.0}).json()["total"] == 0


def test_similarity_compare_uses_ids_and_rejects_foreign_files(env, docs):
    rid = env.c.post("/api/similarity", json={"scan_id": docs.scan_id, "threshold": 0.7}).json()["id"]; wait_run(env.c, rid)
    g = env.c.get(f"/api/similarity/{rid}/groups").json()["items"][0]
    a, b = g["files"][0]["id"], g["files"][1]["id"]
    c = env.c.get(f"/api/similarity/groups/{g['id']}/compare", params={"file_a": a, "file_b": b})
    assert c.status_code == 200 and c.json()["shared_terms"] and c.json()["score"] >= 0.7
    assert env.c.get(f"/api/similarity/groups/{g['id']}/compare", params={"file_a": a, "file_b": a}).status_code == 400
    assert env.c.get(f"/api/similarity/groups/{g['id']}/compare", params={"file_a": a, "file_b": 99999}).status_code == 404


def test_similarity_exact_copies_are_not_reported_as_similar(env, tmp_path):
    root = tmp_path / "same"; root.mkdir(); (root / "x.txt").write_text(TEXT); (root / "y.txt").write_text(TEXT)
    sid = env.c.post("/api/scans", json={"root_folder": str(root)}).json()["id"]; wait(env.c, sid)
    rid = env.c.post("/api/similarity", json={"scan_id": sid, "threshold": 0.5}).json()["id"]
    run = wait_run(env.c, rid)
    assert run["group_count"] == 0 and run["exact_duplicates_excluded"] == 1


def test_similarity_validation_and_state_errors(env, docs):
    assert env.c.post("/api/similarity", json={"scan_id": docs.scan_id, "threshold": 0.1}).status_code == 422
    assert env.c.post("/api/similarity", json={"scan_id": docs.scan_id, "threshold": 1.5}).status_code == 422
    assert env.c.post("/api/similarity", json={"scan_id": 9999}).status_code == 404
    assert env.c.get("/api/similarity/9999").status_code == 404
    assert env.c.get("/api/similarity/9999/groups").status_code == 404
    assert env.c.post("/api/similarity/9999/cancel").status_code == 404


def test_clearing_history_removes_similarity_rows_but_never_files(env, docs):
    rid = env.c.post("/api/similarity", json={"scan_id": docs.scan_id}).json()["id"]; wait_run(env.c, rid)
    assert env.c.delete("/api/history", params={"confirm": "true"}).json()["deleted_scans"] >= 1
    assert env.c.get(f"/api/similarity/{rid}").status_code == 404
    assert (docs.root / "a.txt").exists()
