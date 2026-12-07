"""Large / junk / empty-folder detection and pre-removal validation. Pure core: needs no FastAPI or database."""
import os, threading
import pytest
from app.core import cleanup, scanner

def make_link(monkeypatch, target, link):
    """A real symlink when the OS allows it. Creating symlinks needs a privilege on Windows (WinError 1314), so otherwise a plain
    entry is created and reported as a link through the same is_link() hook the code under test uses; the logic is still exercised."""
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        if os.path.isdir(target):
            os.mkdir(link)
        else:
            open(link, "wb").write(b"stand-in")
        real = cleanup.is_link
        monkeypatch.setattr(cleanup, "is_link", lambda p: os.path.normcase(str(p)) == os.path.normcase(str(link)) or real(p))

def mk(base, rel, data=b"x", mtime=None):
    p = base / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
    if mtime: os.utime(p, (mtime, mtime))
    return str(p)

@pytest.mark.parametrize("name,expected", [
    ("Thumbs.db", True), ("desktop.ini", True), (".DS_Store", True), ("~$report.docx", True), ("download.crdownload", True),
    ("notes.tmp", True), ("a.bak", True), ("file.txt~", True), (".~lock.sheet.ods#", True),
    ("report.docx", False), ("photo.jpg", False), ("app.log", False), ("tmp.txt", False), ("~", False), ("backup_plan.pdf", False)])
def test_junk_patterns(name, expected):
    assert (cleanup.junk_reason(name) is not None) is expected

def test_scan_finds_large_junk_and_empty(tmp_path):
    big = mk(tmp_path, "v/movie.bin", b"0" * 3000)
    mk(tmp_path, "v/small.txt", b"s")
    junk = mk(tmp_path, "d/Thumbs.db", b"j")
    (tmp_path / "empty1").mkdir(); (tmp_path / "tree/a/b").mkdir(parents=True)
    (tmp_path / "keepdir").mkdir(); mk(tmp_path, "keepdir/f.txt")
    r = scanner.scan([str(tmp_path)], large_threshold=2000)
    assert [p for p, *_ in r.large_files] == [os.path.realpath(big)] and r.large_total == 1
    assert [p for p, *_ in r.junk_files] == [os.path.realpath(junk)] and r.junk_files[0][3] == "Windows thumbnail cache"
    empties = sorted(os.path.relpath(p, os.path.realpath(tmp_path)) for p, _ in r.empty_dirs)
    assert empties == ["empty1", "tree"]  # topmost only; tree/a and tree/a/b are covered by it
    assert r.empty_total == 2

def test_scan_root_is_never_reported_even_if_empty(tmp_path):
    (tmp_path / "root").mkdir()
    r = scanner.scan([str(tmp_path / "root")])
    assert r.empty_dirs == [] and r.total_files == 0

def test_folder_with_only_a_file_deep_inside_is_not_empty(tmp_path):
    mk(tmp_path, "a/b/c/f.txt"); (tmp_path / "a/other").mkdir()
    items, total = cleanup.find_empty_dirs([str(tmp_path)])
    assert [os.path.relpath(p, tmp_path) for p, _ in items] == [os.path.join("a", "other")] and total == 1

def test_symlink_counts_as_content_and_is_not_followed(tmp_path, monkeypatch):
    (tmp_path / "target").mkdir(); mk(tmp_path, "target/f.txt")
    (tmp_path / "holder").mkdir(); make_link(monkeypatch, tmp_path / "target", tmp_path / "holder" / "link")
    items, _ = cleanup.find_empty_dirs([str(tmp_path)])
    assert items == []

def test_excluded_and_nonrecursive(tmp_path):
    (tmp_path / "skip").mkdir(); (tmp_path / "x/y").mkdir(parents=True)
    items, _ = cleanup.find_empty_dirs([str(tmp_path)], excluded=[str(tmp_path / "skip")])
    assert [os.path.relpath(p, tmp_path) for p, _ in items] == ["x"]
    items, _ = cleanup.find_empty_dirs([str(tmp_path)], recursive=False)
    assert sorted(os.path.relpath(p, tmp_path) for p, _ in items) == ["skip"]  # x holds a sub-folder, so only direct empties

def test_unreadable_folder_is_not_called_empty(tmp_path):
    d = tmp_path / "locked"; d.mkdir(); d.chmod(0)
    try:
        if os.access(d, os.R_OK):
            pytest.skip("running as root; permissions are not enforced")
        errs = []
        items, _ = cleanup.find_empty_dirs([str(tmp_path)], errors=errs)
        assert items == [] and errs
    finally:
        d.chmod(0o700)

def test_limit_caps_list_but_counts_everything(tmp_path):
    for i in range(5): (tmp_path / f"e{i}").mkdir()
    items, total = cleanup.find_empty_dirs([str(tmp_path)], limit=2)
    assert len(items) == 2 and total == 5

def test_cancel_stops_scan(tmp_path):
    (tmp_path / "e").mkdir(); ev = threading.Event(); ev.set()
    assert scanner.scan([str(tmp_path)], cancel=ev).cancelled

# ---- validation before removal ----
def test_validate_ok_and_scope(tmp_path):
    f = mk(tmp_path, "s/a.tmp", b"abc"); st = os.stat(f)
    assert cleanup.validate_item("junk", f, [str(tmp_path)], st.st_size, st.st_mtime) == (True, "")
    ok, why = cleanup.validate_item("junk", f, [str(tmp_path / "other")], st.st_size, st.st_mtime)
    assert not ok and "outside" in why

def test_validate_rejects_scan_root_itself(tmp_path):
    ok, _ = cleanup.validate_item("empty_folder", str(tmp_path), [str(tmp_path)])
    assert not ok

def test_validate_detects_change_missing_and_rename_to_non_junk(tmp_path):
    f = mk(tmp_path, "a.tmp", b"abc"); st = os.stat(f)
    open(f, "ab").write(b"more")
    assert cleanup.validate_item("junk", f, [str(tmp_path)], st.st_size, st.st_mtime) == (False, "changed since the scan")
    assert cleanup.validate_item("large", str(tmp_path / "gone.bin"), [str(tmp_path)], 1, 1.0) == (False, "no longer exists")
    g = mk(tmp_path, "b.txt", b"z"); sg = os.stat(g)
    assert cleanup.validate_item("junk", g, [str(tmp_path)], sg.st_size, sg.st_mtime) == (False, "no longer matches a junk pattern")

def test_validate_empty_folder_rechecked(tmp_path):
    d = tmp_path / "e" / "n"; d.mkdir(parents=True)
    assert cleanup.validate_item("empty_folder", str(tmp_path / "e"), [str(tmp_path)])[0]
    mk(tmp_path, "e/n/new.txt")
    assert cleanup.validate_item("empty_folder", str(tmp_path / "e"), [str(tmp_path)]) == (False, "folder is no longer empty")

def test_validate_refuses_links_and_relative_paths(tmp_path, monkeypatch):
    t = mk(tmp_path, "t.tmp", b"q"); make_link(monkeypatch, t, tmp_path / "l.tmp")
    assert cleanup.validate_item("junk", str(tmp_path / "l.tmp"), [str(tmp_path)], 1, 0.0) == (False, "is a link; links are never removed")
    assert cleanup.validate_item("junk", "rel/a.tmp", [str(tmp_path)])[0] is False

def test_root_holding_only_empty_folders_reports_them(tmp_path):
    (tmp_path / "a/b").mkdir(parents=True); (tmp_path / "c").mkdir()
    items, total = cleanup.find_empty_dirs([str(tmp_path)])
    assert sorted(os.path.relpath(p, tmp_path) for p, _ in items) == ["a", "c"] and total == 2
