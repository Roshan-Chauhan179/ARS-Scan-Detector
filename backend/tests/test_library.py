"""Cross-folder duplicate detection: persistent index, authorization, matching. Runs without the web stack (stdlib sqlite3)."""
import os, sqlite3, time
import pytest
from app.core import library as lib

PHOTO, PDF, DOCX, XLSX, PPTX, MP4, MP3 = (os.urandom(3000 + i) for i in range(7))

def mk(base, rel, data, mtime=None):
    p = base / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
    if mtime: os.utime(p, (mtime, mtime))
    return str(p)

@pytest.fixture
def conn(tmp_path):
    c = sqlite3.connect(str(tmp_path / "idx.db")); c.execute("PRAGMA foreign_keys=ON"); lib.ensure_schema(c)
    yield c; c.close()

@pytest.fixture
def rs_ra(tmp_path):
    """r.s (the chosen folder) and r.a (elsewhere on the laptop) hold identical content under different names."""
    base = tmp_path / "laptop"
    mk(base, "r.s/photo001.jpg", PHOTO); mk(base, "r.s/sub/report.pdf", PDF); mk(base, "r.s/only_in_rs.txt", b"unique to r.s")
    mk(base, "r.s/deck.pptx", PPTX)
    mk(base, "r.a/IMG_123.jpg", PHOTO); mk(base, "r.a/deep/er/scan_final.pdf", PDF); mk(base, "r.a/only_in_ra.txt", b"unique to r.a")
    mk(base, "r.a/slides_v2.pptx", PPTX)
    return base

def run(conn, *paths):
    fs = [lib.authorize_folder(conn, str(p)) for p in paths]
    for f in fs: lib.index_folder(conn, f["id"])
    return fs

def test_identical_files_with_different_names_are_found(conn, rs_ra):
    rs, ra = run(conn, rs_ra / "r.s", rs_ra / "r.a")
    groups = lib.matches_for_folder(conn, rs["id"])
    by = {g["source_files"][0]["filename"]: g for g in groups}
    assert set(by) == {"photo001.jpg", "report.pdf", "deck.pptx"}  # unique files are not reported
    g = by["photo001.jpg"]
    assert g["other_files"][0]["filename"] == "IMG_123.jpg" and g["other_files"][0]["path"].endswith(os.path.join("r.a", "IMG_123.jpg"))
    assert g["source_files"][0]["path"].endswith(os.path.join("r.s", "photo001.jpg"))
    assert g["message"] == "Duplicate Found: Same photo exists in another folder r.a."
    assert g["status"] == "Exact Duplicate Found" and g["copies"] == 2 and g["file_size"] == len(PHOTO)
    assert by["report.pdf"]["other_files"][0]["filename"] == "scan_final.pdf" and by["report.pdf"]["kind"] == "PDF"
    assert by["report.pdf"]["message"].endswith("another folder er.")  # nested location is named by its own folder

def test_it_works_from_the_other_side_too(conn, rs_ra):
    _, ra = run(conn, rs_ra / "r.s", rs_ra / "r.a")
    assert {g["source_files"][0]["filename"] for g in lib.matches_for_folder(conn, ra["id"])} == {"IMG_123.jpg", "scan_final.pdf", "slides_v2.pptx"}

def test_same_content_different_extension_still_matches(conn, tmp_path):
    mk(tmp_path, "a/x.jpg", PHOTO); mk(tmp_path, "b/y.bin", PHOTO)
    a, _ = run(conn, tmp_path / "a", tmp_path / "b")
    assert len(lib.matches_for_folder(conn, a["id"])) == 1

def test_same_size_different_content_is_not_a_match(conn, tmp_path):
    mk(tmp_path, "a/x.jpg", b"A" * 500); mk(tmp_path, "b/y.jpg", b"B" * 500)
    a, _ = run(conn, tmp_path / "a", tmp_path / "b")
    assert lib.matches_for_folder(conn, a["id"]) == []

def test_copies_inside_one_folder_are_not_cross_folder_matches(conn, tmp_path):
    mk(tmp_path, "a/x.jpg", PHOTO); mk(tmp_path, "a/y.jpg", PHOTO); mk(tmp_path, "b/z.txt", b"zzz")
    a, _ = run(conn, tmp_path / "a", tmp_path / "b")
    assert lib.matches_for_folder(conn, a["id"]) == []

def test_all_locations_listed(conn, tmp_path):
    mk(tmp_path, "s/p.jpg", PHOTO); mk(tmp_path, "r.a/p1.jpg", PHOTO); mk(tmp_path, "r.a/p2.jpg", PHOTO)
    mk(tmp_path, "Downloads/orig.jpg", PHOTO); mk(tmp_path, "Desktop/x.jpg", PHOTO)
    s, *_ = run(conn, tmp_path / "s", tmp_path / "r.a", tmp_path / "Downloads", tmp_path / "Desktop")
    g, = lib.matches_for_folder(conn, s["id"])
    assert g["copies"] == 5 and sorted(o["filename"] for o in g["other_files"]) == ["orig.jpg", "p1.jpg", "p2.jpg", "x.jpg"]
    assert "more location" in g["message"]

def test_persistent_index_survives_restart_and_is_incremental(tmp_path, rs_ra):
    db = str(tmp_path / "persist.db")
    c = sqlite3.connect(db); lib.ensure_schema(c); rs, ra = run(c, rs_ra / "r.s", rs_ra / "r.a"); c.close()
    c = sqlite3.connect(db)  # "restart": a brand-new connection, nothing in memory
    assert [f["file_count"] for f in lib.list_folders(c)] == [4, 4]
    assert len(lib.matches_for_folder(c, rs["id"])) == 3
    st = lib.index_folder(c, rs["id"])
    assert st["hashed"] == 0 and st["reused"] == 4  # unchanged files are not hashed again
    mk(rs_ra, "r.s/new_copy.jpg", PHOTO)  # added later, across sessions
    st = lib.index_folder(c, rs["id"]); assert st["hashed"] == 1
    assert "new_copy.jpg" in {s["filename"] for g in lib.matches_for_folder(c, rs["id"]) for s in g["source_files"]}
    c.close()

def test_changed_deleted_and_stale_files(conn, rs_ra):
    rs, ra = run(conn, rs_ra / "r.s", rs_ra / "r.a")
    os.remove(rs_ra / "r.a" / "IMG_123.jpg")  # index is now stale; the match must not be reported
    assert "photo001.jpg" not in {s["filename"] for g in lib.matches_for_folder(conn, rs["id"]) for s in g["source_files"]}
    st = lib.index_folder(conn, ra["id"]); assert st["removed"] == 1
    mk(rs_ra, "r.a/scan_final.pdf".replace("scan_final", "deep/er/scan_final"), b"edited" * 900)  # content changed
    st = lib.index_folder(conn, ra["id"]); assert st["hashed"] == 1
    assert "report.pdf" not in {s["filename"] for g in lib.matches_for_folder(conn, rs["id"]) for s in g["source_files"]}

def test_empty_files_are_ignored(conn, tmp_path):
    mk(tmp_path, "a/e1.txt", b""); mk(tmp_path, "b/e2.txt", b"")
    a, _ = run(conn, tmp_path / "a", tmp_path / "b")
    assert lib.matches_for_folder(conn, a["id"]) == [] and lib.get_folder(conn, a["id"])["file_count"] == 0

def test_authorization_nesting_rules(conn, tmp_path):
    (tmp_path / "docs" / "work").mkdir(parents=True)
    child = lib.authorize_folder(conn, str(tmp_path / "docs" / "work"))
    parent = lib.authorize_folder(conn, str(tmp_path / "docs"))      # absorbs the child
    assert [f["id"] for f in lib.list_folders(conn)] == [parent["id"]]
    again = lib.authorize_folder(conn, str(tmp_path / "docs" / "work"))  # already covered by the parent
    assert again["id"] == parent["id"] and len(lib.list_folders(conn)) == 1
    assert lib.authorize_folder(conn, str(tmp_path / "docs"))["id"] == parent["id"]  # idempotent

def test_removing_a_folder_never_touches_files(conn, rs_ra):
    rs, ra = run(conn, rs_ra / "r.s", rs_ra / "r.a")
    before = sorted(str(p) for p in rs_ra.rglob("*") if p.is_file())
    assert lib.remove_folder(conn, ra["id"]) and not lib.remove_folder(conn, ra["id"])
    assert sorted(str(p) for p in rs_ra.rglob("*") if p.is_file()) == before
    assert lib.matches_for_folder(conn, rs["id"]) == []

def test_unauthorized_folder_cannot_be_indexed(conn):
    with pytest.raises(LookupError):
        lib.index_folder(conn, 999)

def test_nothing_is_modified_by_indexing_or_matching(conn, rs_ra):
    snap = lambda: {str(p): (p.stat().st_size, p.stat().st_mtime_ns, p.read_bytes()) for p in rs_ra.rglob("*") if p.is_file()}
    before = snap(); rs, _ = run(conn, rs_ra / "r.s", rs_ra / "r.a"); lib.matches_for_folder(conn, rs["id"])
    assert snap() == before

def test_symlinks_are_not_followed(conn, tmp_path):
    mk(tmp_path, "a/real.jpg", PHOTO); mk(tmp_path, "b/other.txt", b"hello")
    try: os.symlink(tmp_path / "a" / "real.jpg", tmp_path / "b" / "link.jpg")
    except (OSError, NotImplementedError): pytest.skip("symlinks not permitted")
    a, b = run(conn, tmp_path / "a", tmp_path / "b")
    assert lib.get_folder(conn, b["id"])["file_count"] == 1 and lib.matches_for_folder(conn, a["id"]) == []

def test_excluded_folders_are_not_indexed(conn, tmp_path):
    mk(tmp_path, "home/docs/a.txt", b"aaaa"); mk(tmp_path, "home/app-uploads/batch/b.txt", b"bbbb")
    f = lib.authorize_folder(conn, str(tmp_path / "home"))
    lib.index_folder(conn, f["id"], excluded=[str(tmp_path / "home" / "app-uploads")])
    assert lib.get_folder(conn, f["id"])["file_count"] == 1

def test_cancel_stops_indexing(conn, rs_ra):
    import threading
    f = lib.authorize_folder(conn, str(rs_ra / "r.s")); ev = threading.Event(); ev.set()
    with pytest.raises(InterruptedError): lib.index_folder(conn, f["id"], cancel=ev)

# ---- individually chosen / uploaded files vs the index
def test_uploaded_files_are_matched_against_indexed_folders(conn, rs_ra, tmp_path):
    run(conn, rs_ra / "r.a")
    up = tmp_path / "staging"; a = mk(up, "my_holiday.jpg", PHOTO); b = mk(up, "brand_new.txt", b"nothing like it"); c = mk(up, "e.txt", b"")
    res = lib.matches_for_files(conn, [(a, "my_holiday.jpg"), (b, "brand_new.txt"), (c, "e.txt")])
    assert res["checked"] == 2 and [s["reason"] for s in res["skipped"]] == ["empty file"]
    g, = res["groups"]
    assert g["source_files"][0]["filename"] == "my_holiday.jpg" and g["other_files"][0]["filename"] == "IMG_123.jpg"
    assert g["message"] == "Duplicate Found: Same photo exists in another folder r.a."
    assert conn.execute("SELECT COUNT(*) FROM library_files").fetchone()[0] == 4  # uploads were not added to the index

def test_kinds():
    assert [lib.kind_of(e) for e in (".JPG", ".mp4", ".mp3", ".pdf", ".docx", ".xlsx", ".pptx", ".7z", ".xyz", "")] == \
        ["photo", "video", "audio", "PDF", "document", "spreadsheet", "presentation", "archive", "file", "file"]

@pytest.mark.parametrize("name,data", [("v.mp4", MP4), ("s.mp3", MP3), ("d.docx", DOCX), ("t.xlsx", XLSX)])
def test_other_supported_types(conn, tmp_path, name, data):
    mk(tmp_path, f"r.s/{name}", data); mk(tmp_path, f"r.a/renamed_{name[::-1]}", data)
    rs, _ = run(conn, tmp_path / "r.s", tmp_path / "r.a")
    assert len(lib.matches_for_folder(conn, rs["id"])) == 1
