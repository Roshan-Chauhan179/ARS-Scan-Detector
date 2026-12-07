import os, threading, pytest
from app.core.scanner import scan
from app.core.deletion import DeletionService, DeletionError

def w(p, data):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return str(p)

def test_identical_content_different_names_and_folders(tmp_path):
    w(tmp_path/"a"/"Project.pdf", b"same"); w(tmp_path/"b"/"Final.pdf", b"same")
    r = scan([str(tmp_path)])
    assert len(r.groups) == 1 and len(r.groups[0].files) == 2 and r.recoverable_bytes == 4

def test_same_name_different_content(tmp_path):
    w(tmp_path/"a"/"x.txt", b"one!"); w(tmp_path/"b"/"x.txt", b"two!")
    assert scan([str(tmp_path)]).groups == []

def test_empty_folder(tmp_path):
    r = scan([str(tmp_path)])
    assert r.total_files == 0 and r.groups == []

def test_empty_files_are_exact_duplicates(tmp_path):
    # Two zero-byte files have identical (empty) content, so they are exact duplicates.
    w(tmp_path/"e1", b""); w(tmp_path/"sub"/"e2.txt", b""); w(tmp_path/"nonempty", b"x")
    r = scan([str(tmp_path)])
    assert len(r.groups) == 1 and len(r.groups[0].files) == 2
    assert r.groups[0].size == 0 and r.recoverable_bytes == 0
    assert r.groups[0].sha256 == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

def test_single_empty_file_is_not_a_duplicate(tmp_path):
    w(tmp_path/"only", b"")
    assert scan([str(tmp_path)]).groups == []

def test_large_file_chunked(tmp_path):
    big = os.urandom(1024) * 3000  # ~3 MB, spans multiple chunks
    w(tmp_path/"1.bin", big); w(tmp_path/"2.bin", big)
    assert len(scan([str(tmp_path)]).groups) == 1

def test_extension_filter_and_exclusion(tmp_path):
    w(tmp_path/"a.txt", b"zz"); w(tmp_path/"skip"/"b.txt", b"zz"); w(tmp_path/"c.log", b"zz")
    r = scan([str(tmp_path)], extensions=["txt"], excluded=[str(tmp_path/"skip")])
    assert r.total_files == 1 and r.groups == []

def test_cancel(tmp_path):
    w(tmp_path/"a", b"zz"); w(tmp_path/"b", b"zz")
    ev = threading.Event(); ev.set()
    assert scan([str(tmp_path)], cancel=ev).cancelled

def test_inaccessible_file_recorded(tmp_path, monkeypatch):
    a, b = w(tmp_path/"a", b"zz"), w(tmp_path/"b", b"zz")
    import app.core.scanner as s
    real = s.hash_file
    monkeypatch.setattr(s, "hash_file", lambda p, c=None: (_ for _ in ()).throw(PermissionError("denied")) if p == a else real(p, c))
    r = scan([str(tmp_path)])
    assert r.errors and r.groups == []

def test_modified_during_scan(tmp_path, monkeypatch):
    a, b = w(tmp_path/"a", b"zz"), w(tmp_path/"b", b"zz")
    import app.core.scanner as s
    real = s.hash_file
    def mod(p, c=None):
        h = real(p, c)
        if p == a: open(p, "ab").write(b"!")
        return h
    monkeypatch.setattr(s, "hash_file", mod)
    r = scan([str(tmp_path)])
    assert any("modified during scan" in m for _, m in r.errors) and r.groups == []

def setup_dups(tmp_path):
    keep = w(tmp_path/"a"/"keep.txt", b"data"); dup = w(tmp_path/"b"/"dup.txt", b"data")
    os.utime(keep, (1, 1))
    return keep, dup, scan([str(tmp_path)])

def test_delete_flow_and_keep_protection(tmp_path):
    keep, dup, r = setup_dups(tmp_path); trashed = []
    svc = DeletionService([str(tmp_path)], r.groups, trash=trashed.append)
    assert r.groups[0].suggested_keep == keep
    with pytest.raises(DeletionError): svc.confirm([keep], True)
    assert svc.preview([dup])["total_bytes"] == 4
    with pytest.raises(DeletionError): svc.confirm([dup], False)   # cancellation path
    assert trashed == []
    assert svc.confirm([dup], True)[0].ok and trashed == [dup]

def test_rejects_untrusted_and_out_of_scope_paths(tmp_path):
    keep, dup, r = setup_dups(tmp_path)
    svc = DeletionService([str(tmp_path/"a")], r.groups, trash=lambda p: None)
    with pytest.raises(DeletionError): svc.preview([str(tmp_path/"a"/".."/"b"/"dup.txt")])
    with pytest.raises(DeletionError): svc.preview(["/etc/passwd"])
    with pytest.raises(DeletionError): svc.preview([dup])  # scanned, but outside authorized root

def test_changed_file_not_deleted(tmp_path):
    keep, dup, r = setup_dups(tmp_path); trashed = []
    open(dup, "wb").write(b"edit")
    out = DeletionService([str(tmp_path)], r.groups, trash=trashed.append).confirm([dup], True)
    assert not out[0].ok and trashed == []

def test_cannot_remove_all_copies(tmp_path):
    keep, dup, r = setup_dups(tmp_path)
    with pytest.raises(DeletionError):
        DeletionService([str(tmp_path)], r.groups, trash=lambda p: None).preview([keep, dup])
