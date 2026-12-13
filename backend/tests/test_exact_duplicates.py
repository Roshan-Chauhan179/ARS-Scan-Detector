"""Exact-duplicate guarantees: same SHA-256 => duplicate, any byte difference => NOT a duplicate.
Pure-Python tests of the engine (no web framework needed). Images are real PNGs built here with zlib, so
"edited" and "resized" images are genuinely different pictures, not just renamed bytes."""
import hashlib, os, struct, zlib
import pytest
from app.core.deletion import DeletionError, DeletionService
from app.core.scanner import scan
from app.utils.local import sibling_folders
from app.utils.paths import PathRejected, check_scan_file, check_scan_root


def png(w, h, pixel):
    """Minimal valid RGB PNG; pixel(x, y) -> (r, g, b)."""
    raw = b"".join(b"\x00" + b"".join(bytes(pixel(x, y)) for x in range(w)) for y in range(h))
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")

def gradient(x, y): return (x * 8 % 256, y * 8 % 256, (x + y) * 4 % 256)
def edited(x, y): return (255, 0, 0) if (x, y) == (3, 3) else gradient(x, y)         # one pixel changed
def upscaled(x, y): return gradient(x // 2, y // 2)                                    # 2x resize of the same picture

def w(p, data):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return str(p)

def paths(group): return sorted(f.path for f in group.files)


# 1. same image, different filenames
def test_same_image_with_different_filenames(tmp_path):
    data = png(32, 32, gradient)
    a, b = w(tmp_path / "photo.png", data), w(tmp_path / "IMG_0001 (copy).png", data)
    r = scan([str(tmp_path)])
    assert len(r.groups) == 1 and paths(r.groups[0]) == sorted([a, b])
    assert r.groups[0].sha256 == hashlib.sha256(data).hexdigest()

# 2. same PDF in different folders
def test_same_pdf_in_different_folders(tmp_path):
    pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n" + os.urandom(500)
    a, b = w(tmp_path / "Invoices" / "inv.pdf", pdf), w(tmp_path / "Archive" / "2026" / "inv-final.pdf", pdf)
    r = scan([str(tmp_path / "Invoices"), str(tmp_path / "Archive")])
    assert len(r.groups) == 1 and paths(r.groups[0]) == sorted([a, b])

# 3. same document, different filenames (DOCX is a zip; bytes are what matter)
def test_same_document_with_different_filenames(tmp_path):
    docx = b"PK\x03\x04" + os.urandom(2000)
    a, b = w(tmp_path / "report.docx", docx), w(tmp_path / "report_backup_final.docx", docx)
    r = scan([str(tmp_path)])
    assert len(r.groups) == 1 and paths(r.groups[0]) == sorted([a, b])

# 4. same file in three different folders, with completely unrelated folder names (spec example)
def test_same_file_in_three_differently_named_folders(tmp_path):
    data = png(16, 16, gradient)
    a = w(tmp_path / "Project-A" / "photo.jpg", data)
    b = w(tmp_path / "Backup-2026" / "image123.jpg", data)
    c = w(tmp_path / "Personal-Data" / "copy.png", data)
    r = scan([str(tmp_path / "Project-A"), str(tmp_path / "Backup-2026"), str(tmp_path / "Personal-Data")])
    assert len(r.groups) == 1 and len(r.groups[0].files) == 3 and paths(r.groups[0]) == sorted([a, b, c])

# 5. similar but different images are NOT duplicates
def test_similar_images_are_not_duplicates(tmp_path):
    w(tmp_path / "a.png", png(32, 32, gradient))
    w(tmp_path / "b.png", png(32, 32, lambda x, y: tuple(min(255, v + 1) for v in gradient(x, y))))  # +1 brightness
    r = scan([str(tmp_path)])
    assert r.total_files == 2 and r.groups == []

# 6. edited image is NOT an exact duplicate
def test_edited_image_is_not_a_duplicate(tmp_path):
    w(tmp_path / "orig.png", png(32, 32, gradient)); w(tmp_path / "edited.png", png(32, 32, edited))
    assert scan([str(tmp_path)]).groups == []

# 7. resized image is NOT an exact duplicate
def test_resized_image_is_not_a_duplicate(tmp_path):
    w(tmp_path / "orig.png", png(16, 16, gradient)); w(tmp_path / "big.png", png(32, 32, upscaled))
    assert scan([str(tmp_path)]).groups == []

# 8. one-byte difference (every position class: first, middle, last byte; same size)
@pytest.mark.parametrize("pos", [0, 5000, 9999])
def test_one_byte_difference_is_not_a_duplicate(tmp_path, pos):
    base = bytearray(os.urandom(10_000)); other = bytearray(base); other[pos] ^= 0x01
    w(tmp_path / "x.bin", bytes(base)); w(tmp_path / "y.bin", bytes(other))
    assert scan([str(tmp_path)]).groups == []

def test_appended_byte_is_not_a_duplicate(tmp_path):
    w(tmp_path / "x.bin", b"abc"); w(tmp_path / "y.bin", b"abcd")
    assert scan([str(tmp_path)]).groups == []

# 9. different extensions, identical bytes -> duplicate; same extension, different bytes -> not
def test_different_extensions_identical_bytes(tmp_path):
    data = os.urandom(3000)
    a, b, c = w(tmp_path / "a.jpg", data), w(tmp_path / "b.pdf", data), w(tmp_path / "noextension", data)
    r = scan([str(tmp_path)])
    assert len(r.groups) == 1 and paths(r.groups[0]) == sorted([a, b, c])

def test_same_name_same_extension_different_bytes_not_duplicate(tmp_path):
    w(tmp_path / "d1" / "same.txt", b"one"); w(tmp_path / "d2" / "same.txt", b"two")
    assert scan([str(tmp_path)]).groups == []

@pytest.mark.parametrize("name,data", [("a.mp4", os.urandom(4096)), ("a.mkv", b"\x1aE\xdf\xa3" + os.urandom(900)),
                                       ("a.xlsx", b"PK\x03\x04" + os.urandom(900)), ("a.txt", b"hello\nworld\n"),
                                       ("a.gif", b"GIF89a" + os.urandom(100)), ("a.avi", b"RIFF" + os.urandom(300))])
def test_every_file_type_is_compared_by_bytes_only(tmp_path, name, data):
    w(tmp_path / "x" / name, data); w(tmp_path / "y" / ("renamed_" + name + ".bak"), data)
    assert len(scan([str(tmp_path)]).groups) == 1

def test_large_file_is_hashed_in_chunks(tmp_path):
    data = os.urandom(3 * 1024 * 1024 + 17)  # > 3 chunks of 1 MiB
    w(tmp_path / "a.bin", data); w(tmp_path / "b.bin", data)
    r = scan([str(tmp_path)])
    assert len(r.groups) == 1 and r.groups[0].sha256 == hashlib.sha256(data).hexdigest()

# 10. nested folder scanning
def test_nested_folders_are_scanned_recursively(tmp_path):
    data = b"nested-dup"
    a = w(tmp_path / "top.txt", data); b = w(tmp_path / "l1" / "l2" / "l3" / "l4" / "deep.txt", data)
    r = scan([str(tmp_path)])
    assert paths(r.groups[0]) == sorted([a, b])
    assert scan([str(tmp_path)], recursive=False).groups == []  # non-recursive really stops at the top level

# 11. multiple files and folders, mixed (individual files are valid scan targets)
def test_individual_files_and_folders_mixed(tmp_path):
    data = b"mixed-selection"
    f1 = w(tmp_path / "loose" / "one.dat", data)
    f2 = w(tmp_path / "other" / "two.dat", data)
    folder_file = w(tmp_path / "folder" / "inside" / "three.bin", data)
    w(tmp_path / "other" / "not-selected.dat", data)   # same bytes, but nobody selected it
    r = scan([f1, f2, str(tmp_path / "folder")])
    assert paths(r.groups[0]) == sorted([f1, f2, folder_file])
    assert r.total_files == 3

def test_two_individual_files_only(tmp_path):
    a = w(tmp_path / "p" / "a.png", b"same"); b = w(tmp_path / "q" / "b.jpg", b"same")
    r = scan([a, b])
    assert paths(r.groups[0]) == sorted([a, b]) and r.empty_dirs == [] and r.errors == []

def test_single_file_is_never_its_own_duplicate(tmp_path):
    a = w(tmp_path / "a.txt", b"x")
    assert scan([a, a, str(tmp_path)]).groups == []

def test_file_inside_selected_folder_is_scanned_once(tmp_path):
    a = w(tmp_path / "d" / "a.txt", b"x")
    r = scan([str(tmp_path / "d"), a])
    assert r.total_files == 1 and r.groups == []

def test_file_selection_respects_symlink_skip(tmp_path):
    t = w(tmp_path / "t.txt", b"data"); l = tmp_path / "link.txt"
    try:
        os.symlink(t, l)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    assert scan([t, str(l)]).total_files == 1  # the link is not followed or counted
    with pytest.raises(PathRejected, match="Links are not scanned"):
        check_scan_file(str(l))

# 12. permission-denied folders / files: clear errors, never a crash, never a wrong group
def test_unreadable_folder_is_reported_not_fatal(tmp_path):
    ok = w(tmp_path / "ok" / "a.txt", b"dup"); w(tmp_path / "ok" / "b.txt", b"dup")
    locked = tmp_path / "locked"; w(locked / "c.txt", b"dup")
    os.chmod(locked, 0)
    try:
        if os.access(locked, os.R_OK):
            pytest.skip("running as root: chmod 000 cannot deny access")
        r = scan([str(tmp_path)])
        assert any("locked" in p for p, _ in r.errors)            # the denial is reported with the path
        assert len(r.groups) == 1 and len(r.groups[0].files) == 2  # the readable files still work
    finally:
        os.chmod(locked, 0o755)

def test_unreadable_file_during_hashing_is_reported(tmp_path, monkeypatch):
    a = w(tmp_path / "a.txt", b"dup"); b = w(tmp_path / "b.txt", b"dup"); c = w(tmp_path / "c.txt", b"dup")
    import app.core.scanner as sc
    real = sc.hash_file
    def deny(path, cancel=None):
        if path == b: raise PermissionError(13, "Permission denied", path)
        return real(path, cancel)
    monkeypatch.setattr(sc, "hash_file", deny)
    r = scan([str(tmp_path)])
    assert any(p == b and "Permission denied" in m for p, m in r.errors)
    assert paths(r.groups[0]) == sorted([a, c])  # the denied file is never guessed to be a duplicate

def test_path_validation_gives_clear_permission_errors(tmp_path, monkeypatch):
    d = tmp_path / "d"; d.mkdir(); f = w(d / "f.txt", b"x")
    monkeypatch.setattr(os, "access", lambda *a, **k: False)
    with pytest.raises(PathRejected) as e1: check_scan_root(str(d))
    with pytest.raises(PathRejected) as e2: check_scan_file(f)
    assert e1.value.status == 403 and "Permission denied" in e1.value.message
    assert e2.value.status == 403 and "Permission denied" in e2.value.message

def test_path_validation_rejects_bad_targets(tmp_path):
    f = w(tmp_path / "f.txt", b"x")
    for bad, status in (("relative/x", 400), (str(tmp_path / "nope"), 400), (os.path.abspath(os.sep), 403), ("", 400)):
        with pytest.raises(PathRejected) as e: check_scan_root(bad)
        assert e.value.status == status
    with pytest.raises(PathRejected): check_scan_root(f)          # a file is not a folder
    with pytest.raises(PathRejected): check_scan_file(str(tmp_path))  # a folder is not a file

# sibling-folder option: asks nothing silently, lists names only, refuses drive roots
def test_sibling_folders_listing(tmp_path):
    for n in ("Project-A", "Backup-2026", "Personal-Data"): (tmp_path / n).mkdir()
    w(tmp_path / "loose-file.txt", b"x")
    r = sibling_folders(str(tmp_path / "Project-A"))
    assert r["parent"] == str(tmp_path) and [s["name"] for s in r["siblings"]] == ["Backup-2026", "Personal-Data"]
    assert all(s["readable"] for s in r["siblings"])  # the selected folder itself and plain files are not listed

def test_sibling_listing_refuses_a_top_level_folder(tmp_path):
    candidates = ("/tmp", "/home", "/var") if os.name != "nt" else (os.path.splitdrive(str(tmp_path))[0] + os.sep,)
    top = next(p for p in candidates if os.path.isdir(p) and os.path.dirname(os.path.realpath(p)) == os.path.realpath(os.path.join(p, os.pardir)))
    with pytest.raises(PathRejected):
        sibling_folders(top)  # its parent is the drive root

# 13. repeated scans give identical, stable results
def test_repeated_scans_are_stable(tmp_path):
    data = b"rep"
    w(tmp_path / "a" / "1.txt", data); w(tmp_path / "b" / "2.txt", data); w(tmp_path / "b" / "u.txt", b"unique")
    def snap():
        r = scan([str(tmp_path)])
        return r.total_files, [(g.sha256, g.size, paths(g), g.suggested_keep) for g in r.groups]
    assert snap() == snap() == snap()

def test_changed_file_between_scans_is_reflected(tmp_path):
    a = w(tmp_path / "a.txt", b"same"); b = w(tmp_path / "b.txt", b"same")
    assert len(scan([str(tmp_path)]).groups) == 1
    (tmp_path / "b.txt").write_bytes(b"same!")   # no cache may keep reporting the old result
    assert scan([str(tmp_path)]).groups == []

# 14. safe deletion and last-copy protection
def _svc(tmp_path, n=3, data=b"safe-delete"):
    files = [w(tmp_path / f"d{i}" / "f.txt", data) for i in range(n)]
    for i, f in enumerate(files): os.utime(f, (1000 + i, 1000 + i))   # d0 is oldest -> suggested keep
    r = scan([str(tmp_path)]); moved = []
    return files, r, moved, DeletionService([str(tmp_path)], r.groups, trash=moved.append)

def test_delete_selected_copies_only_after_explicit_confirmation(tmp_path):
    files, r, moved, svc = _svc(tmp_path)
    assert svc.preview(files[1:])["count"] == 2 and moved == []           # preview never deletes
    with pytest.raises(DeletionError, match="confirmation"): svc.confirm(files[1:], False)
    assert moved == []
    assert [o.ok for o in svc.confirm(files[1:], True)] == [True, True] and sorted(moved) == sorted(files[1:])

def test_never_deletes_every_copy(tmp_path):
    files, r, moved, svc = _svc(tmp_path)
    with pytest.raises(DeletionError, match="keep copy|every copy"): svc.confirm(files, True)  # two independent guards
    with pytest.raises(DeletionError, match="keep copy"): svc.confirm([files[0]], True)
    assert moved == []

def test_last_remaining_copy_is_protected_when_other_copies_vanished_after_scan(tmp_path):
    files, r, moved, svc = _svc(tmp_path)
    os.remove(files[0]); os.remove(files[2])          # someone removed the others after the scan
    out = svc.confirm([files[1]], True)
    assert not out[0].ok and "no other identical copy" in out[0].message and moved == [] and os.path.exists(files[1])

def test_last_copy_protected_when_the_other_copy_was_edited_after_scan(tmp_path):
    files, r, moved, svc = _svc(tmp_path, n=2)
    with open(files[0], "ab") as fh: fh.write(b"x")   # the keeper no longer has the same bytes
    out = svc.confirm([files[1]], True)
    assert not out[0].ok and moved == []

def test_file_changed_after_scan_is_not_deleted(tmp_path):
    files, r, moved, svc = _svc(tmp_path)
    with open(files[1], "ab") as fh: fh.write(b"x")
    out = {o.path: o for o in svc.confirm(files[1:], True)}
    assert not out[files[1]].ok and "changed" in out[files[1]].message and out[files[2]].ok and moved == [files[2]]

def test_missing_and_locked_files_fail_safely(tmp_path):
    files, r, moved, svc = _svc(tmp_path)
    os.remove(files[1])
    def lock(p): raise PermissionError(13, "Permission denied", p)
    svc.trash = lock
    out = {o.path: o for o in svc.confirm(files[1:], True)}
    assert not out[files[1]].ok and not out[files[2]].ok and "inaccessible" in out[files[2]].message
    assert os.path.exists(files[2])

def test_cannot_delete_files_outside_scope_or_outside_any_group(tmp_path):
    files, r, moved, svc = _svc(tmp_path)
    stranger = w(tmp_path / "stranger.txt", b"safe-delete")
    with pytest.raises(DeletionError, match="Not part of a scanned"): svc.confirm([stranger], True)
    narrow = DeletionService([str(tmp_path / "d0")], r.groups, trash=moved.append)
    with pytest.raises(DeletionError, match="Outside authorized scope"): narrow.confirm([files[1]], True)

def test_individually_selected_files_can_be_deleted_only_within_selection(tmp_path):
    a = w(tmp_path / "x" / "a.txt", b"pair"); b = w(tmp_path / "y" / "b.txt", b"pair"); c = w(tmp_path / "z" / "c.txt", b"pair")
    os.utime(a, (1, 1))
    r = scan([a, b]); moved = []
    svc = DeletionService([a, b], r.groups, trash=moved.append)      # file roots: scope is exactly those files
    assert [o.ok for o in svc.confirm([b], True)] == [True] and moved == [b]
    with pytest.raises(DeletionError, match="Not part of a scanned"): svc.confirm([c], True)

