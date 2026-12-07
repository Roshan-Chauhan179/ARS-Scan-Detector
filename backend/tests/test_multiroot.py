import os
import pytest
from app.core.scanner import normalize_roots, scan
from app.core.deletion import DeletionService, DeletionError


def w(p, data):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return str(p)


def test_duplicates_are_found_across_separate_roots(tmp_path):
    a = w(tmp_path / "r1" / "x.bin", b"same-content"); b = w(tmp_path / "r2" / "y.bin", b"same-content")
    r = scan([str(tmp_path / "r1"), str(tmp_path / "r2")])
    assert r.total_files == 2 and len(r.groups) == 1
    assert sorted(f.path for f in r.groups[0].files) == sorted([a, b])


def test_nested_and_repeated_roots_do_not_double_scan(tmp_path):
    w(tmp_path / "top" / "sub" / "f.txt", b"only-one-copy")
    r = scan([str(tmp_path / "top"), str(tmp_path / "top" / "sub"), str(tmp_path / "top")])
    assert r.total_files == 1 and r.groups == []  # a file must never be its own duplicate
    assert len(r.roots) == 1 and len(r.roots_dropped) == 1 and "already covered" in r.roots_dropped[0][1]


def test_sibling_with_shared_prefix_is_not_treated_as_nested(tmp_path):
    (tmp_path / "data").mkdir(); (tmp_path / "data2").mkdir()
    kept, dropped = normalize_roots([str(tmp_path / "data"), str(tmp_path / "data2")])
    assert len(kept) == 2 and dropped == []


def test_extension_stats_cover_all_files_not_just_duplicates(tmp_path):
    w(tmp_path / "a.txt", b"1234"); w(tmp_path / "b.txt", b"12345678"); w(tmp_path / "c.PDF", b"pdf!")
    w(tmp_path / "noext", b"zz"); w(tmp_path / "empty.txt", b"")
    r = scan([str(tmp_path)])
    assert r.total_files == 5 and r.total_bytes == 4 + 8 + 4 + 2
    assert r.ext_stats[".txt"] == [3, 12] and r.ext_stats[".pdf"] == [1, 4] and r.ext_stats[""] == [1, 2]


def test_extension_filter_restricts_stats_too(tmp_path):
    w(tmp_path / "a.txt", b"1"); w(tmp_path / "b.jpg", b"22")
    r = scan([str(tmp_path)], extensions=["txt"])
    assert set(r.ext_stats) == {".txt"} and r.total_files == 1


def test_deletion_scope_allows_any_scanned_root_and_rejects_others(tmp_path):
    a = w(tmp_path / "r1" / "k.txt", b"dup"); b = w(tmp_path / "r2" / "d.txt", b"dup")
    outside = w(tmp_path / "other" / "d.txt", b"dup")
    os.utime(a, (1, 1))
    r = scan([str(tmp_path / "r1"), str(tmp_path / "r2")])
    moved = []
    svc = DeletionService([str(tmp_path / "r1"), str(tmp_path / "r2")], r.groups, trash=moved.append)
    assert svc.preview([b])["count"] == 1
    assert [o.ok for o in svc.confirm([b], True)] == [True] and moved == [b]
    svc2 = DeletionService([str(tmp_path / "r1")], r.groups, trash=moved.append)  # r2 not authorized here
    with pytest.raises(DeletionError, match="Outside authorized scope"):
        svc2.preview([b])
    with pytest.raises(DeletionError, match="Not part of a scanned"):
        svc.preview([outside])


def test_windows_junctions_are_treated_as_links_and_skipped(tmp_path, monkeypatch):
    real = tmp_path / "real"; w(real / "a.txt", b"junction-target")
    (tmp_path / "scan").mkdir(); w(tmp_path / "scan" / "own.txt", b"own")
    junction = tmp_path / "scan" / "jct"; junction.mkdir()  # stands in for an NTFS junction
    w(junction / "inside.txt", b"junction-target")
    import app.core.scanner as sc
    monkeypatch.setattr(sc.os.path, "isjunction", lambda p: os.path.normcase(p) == os.path.normcase(str(junction)), raising=False)
    r = scan([str(tmp_path / "scan")])
    assert r.total_files == 1 and r.groups == []  # nothing under the junction was followed


def test_is_link_detects_symlinks(tmp_path):
    from app.core.scanner import is_link
    t = tmp_path / "t"; t.write_bytes(b"x")
    l = tmp_path / "l"
    try:
        os.symlink(t, l)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    assert is_link(str(l)) and not is_link(str(t))
