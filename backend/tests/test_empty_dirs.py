"""Empty-folder removal: real deletion in temporary directories only. Anything that must be refused is also given a
recording `remover`, so even a bug could never touch a real folder. Runs without FastAPI."""
import errno, os
import pytest
from app.core import empty_dirs as ed
from app.core.empty_dirs import DELETED, FAILED, READY, SKIPPED, check_empty_dir, remove_empty_dir


def mkdir(p): p.mkdir(parents=True, exist_ok=True); return str(p)
def touch(p, data=b"x"): p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return str(p)

class Recorder:
    def __init__(self): self.calls = []
    def __call__(self, p): self.calls.append(p)


def test_single_empty_folder_is_really_deleted(tmp_path):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "empty")
    assert check_empty_dir(d, [root]) == (READY, "")
    assert remove_empty_dir(d, [root]) == (DELETED, "deleted")
    assert not os.path.exists(d) and os.path.isdir(root)

def test_multiple_empty_folders_each_handled_independently(tmp_path):
    root = mkdir(tmp_path / "root")
    empties = [mkdir(tmp_path / "root" / n) for n in ("a", "b", "c/d")]
    full = mkdir(tmp_path / "root" / "full"); touch(tmp_path / "root" / "full" / "f.txt")
    out = {p: remove_empty_dir(p, [root]) for p in empties + [full]}
    assert out[empties[0]][0] == out[empties[1]][0] == out[empties[2]][0] == DELETED
    assert out[full][0] == SKIPPED and os.path.exists(full)       # one refusal does not stop the others
    assert os.path.isdir(os.path.join(root, "c"))                  # parent of c/d untouched

def test_preview_and_cancel_delete_nothing(tmp_path):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "e")
    rec = Recorder()
    for _ in range(3): assert check_empty_dir(d, [root])[0] == READY   # previewing is read-only
    assert os.path.isdir(d) and rec.calls == []                         # "Cancel" = never calling remove_empty_dir

def test_folder_with_a_file_is_rejected(tmp_path):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "has_file"); f = touch(tmp_path / "root" / "has_file" / "a.txt", b"keep me")
    rec = Recorder()
    st, msg = remove_empty_dir(d, [root], remover=rec)
    assert st == SKIPPED and "contains" in msg and rec.calls == []
    assert open(f, "rb").read() == b"keep me"

def test_folder_with_only_a_subfolder_is_rejected_not_recursed(tmp_path):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "outer"); inner = mkdir(tmp_path / "root" / "outer" / "inner")
    rec = Recorder()
    assert remove_empty_dir(d, [root], remover=rec)[0] == SKIPPED and rec.calls == [] and os.path.isdir(inner)

def test_hidden_files_count_as_content(tmp_path):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "h"); touch(tmp_path / "root" / "h" / ".hidden")
    assert remove_empty_dir(d, [root])[0] == SKIPPED and os.path.exists(os.path.join(d, ".hidden"))

def test_system_folder_is_rejected(tmp_path, monkeypatch):
    sysroot = mkdir(tmp_path / "Windows"); sub = mkdir(tmp_path / "Windows" / "emptyish")
    monkeypatch.setenv("SystemRoot", sysroot)
    rec = Recorder()
    st, msg = remove_empty_dir(sub, [str(tmp_path)], remover=rec)
    assert st == SKIPPED and "system" in msg and rec.calls == [] and os.path.isdir(sub)

@pytest.mark.skipif(os.name == "nt", reason="POSIX system folders")
def test_real_posix_system_folder_is_rejected_without_touching_it():
    rec = Recorder()
    assert remove_empty_dir("/usr/share", ["/usr"], remover=rec)[0] == SKIPPED and rec.calls == []
    assert remove_empty_dir("/etc", ["/"], remover=rec)[0] == SKIPPED and rec.calls == []

def test_drive_root_is_rejected():
    rec = Recorder(); root = os.path.abspath(os.sep)
    st, msg = remove_empty_dir(root, [root], remover=rec)
    assert st == SKIPPED and "drive root" in msg and rec.calls == []

def test_scan_root_itself_is_never_removed(tmp_path):
    root = mkdir(tmp_path / "root")    # empty, but it is the folder the user scanned
    rec = Recorder()
    assert remove_empty_dir(root, [root], remover=rec)[0] == SKIPPED and rec.calls == [] and os.path.isdir(root)

def test_unauthorized_path_is_rejected(tmp_path):
    root = mkdir(tmp_path / "scanned"); other = mkdir(tmp_path / "other" / "empty")
    rec = Recorder()
    st, msg = remove_empty_dir(other, [root], remover=rec)
    assert st == SKIPPED and "outside" in msg and rec.calls == [] and os.path.isdir(other)

def test_sibling_with_shared_prefix_is_not_in_scope(tmp_path):
    root = mkdir(tmp_path / "data"); other = mkdir(tmp_path / "data2" / "e")
    assert remove_empty_dir(other, [root], remover=Recorder())[0] == SKIPPED and os.path.isdir(other)

@pytest.mark.parametrize("bad", ["relative/empty", "", "a\x00b"])
def test_relative_and_malformed_paths_are_rejected(tmp_path, bad):
    assert remove_empty_dir(bad, [str(tmp_path)], remover=Recorder())[0] == SKIPPED

def test_path_traversal_is_rejected(tmp_path):
    root = mkdir(tmp_path / "root"); victim = mkdir(tmp_path / "victim")
    sneaky = os.path.join(root, "sub", "..", "..", "victim"); mkdir(tmp_path / "root" / "sub")
    rec = Recorder()
    st, msg = remove_empty_dir(sneaky, [root], remover=rec)
    assert st == SKIPPED and "traversal" in msg and rec.calls == [] and os.path.isdir(victim)

def test_symlink_to_empty_folder_is_skipped_and_target_survives(tmp_path):
    root = mkdir(tmp_path / "root"); target = mkdir(tmp_path / "elsewhere" / "empty")
    link = os.path.join(root, "link")
    try: os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError): pytest.skip("symlinks unavailable")
    rec = Recorder()
    st, msg = remove_empty_dir(link, [root], remover=rec)
    assert st == SKIPPED and rec.calls == [] and os.path.islink(link) and os.path.isdir(target)  # target outside scope

def test_symlink_to_empty_folder_inside_scope_is_refused_as_a_link(tmp_path):
    root = mkdir(tmp_path / "root"); target = mkdir(tmp_path / "root" / "real_empty")
    link = os.path.join(root, "link")
    try: os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError): pytest.skip("symlinks unavailable")
    rec = Recorder()
    st, msg = remove_empty_dir(link, [root], remover=rec)
    assert st == SKIPPED and "link" in msg and rec.calls == [] and os.path.islink(link) and os.path.isdir(target)

def test_path_through_a_symlinked_parent_is_refused(tmp_path):
    root = mkdir(tmp_path / "root"); real = mkdir(tmp_path / "real_parent" / "empty")
    link = os.path.join(root, "via")
    try: os.symlink(tmp_path / "real_parent", link, target_is_directory=True)
    except (OSError, NotImplementedError): pytest.skip("symlinks unavailable")
    st, _ = remove_empty_dir(os.path.join(link, "empty"), [root], remover=Recorder())
    assert st == SKIPPED and os.path.isdir(real)

def test_windows_reparse_point_is_skipped(tmp_path, monkeypatch):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "junction_like")
    monkeypatch.setattr(ed, "_is_reparse", lambda p: os.path.normcase(p) == os.path.normcase(d))
    rec = Recorder()
    st, msg = remove_empty_dir(d, [root], remover=rec)
    assert st == SKIPPED and "reparse" in msg and rec.calls == [] and os.path.isdir(d)

def test_junction_detected_through_is_link_hook(tmp_path, monkeypatch):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "jct")
    monkeypatch.setattr(ed.cleanup, "is_link", lambda p: os.path.normcase(str(p)) == os.path.normcase(d))
    assert remove_empty_dir(d, [root], remover=Recorder())[0] == SKIPPED and os.path.isdir(d)

def test_nonexistent_folder(tmp_path):
    root = mkdir(tmp_path / "root")
    st, msg = remove_empty_dir(os.path.join(root, "ghost"), [root], remover=Recorder())
    assert (st, msg) == (SKIPPED, "no longer exists")

def test_a_file_path_is_not_a_folder_and_is_never_deleted(tmp_path):
    root = mkdir(tmp_path / "root"); f = touch(tmp_path / "root" / "file.txt")
    st, msg = remove_empty_dir(f, [root], remover=Recorder())
    assert st == SKIPPED and msg == "not a folder" and os.path.isfile(f)

def test_permission_error_when_removing_is_reported_as_failed(tmp_path):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "locked")
    def deny(p): raise PermissionError(errno.EACCES, "Permission denied", p)
    st, msg = remove_empty_dir(d, [root], remover=deny)
    assert st == FAILED and "permission denied" in msg and d not in msg and os.path.isdir(d)  # no path leaked in the message

def test_unreadable_folder_is_reported_as_failed(tmp_path, monkeypatch):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "noaccess")
    real = os.scandir
    def deny(p):
        if os.path.normcase(str(p)) == os.path.normcase(d): raise PermissionError(errno.EACCES, "Permission denied", str(p))
        return real(p)
    monkeypatch.setattr(ed.os, "scandir", deny)
    st, msg = remove_empty_dir(d, [root], remover=Recorder())
    assert st == FAILED and "permission" in msg

def test_real_chmod_unreadable_folder(tmp_path):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "noaccess"); os.chmod(d, 0)
    try:
        if os.access(d, os.R_OK): pytest.skip("running as root: chmod 000 cannot deny access")
        assert remove_empty_dir(d, [root])[0] == FAILED
    finally:
        os.chmod(d, 0o755)

def test_other_os_error_is_failed_with_reason_only(tmp_path):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "busy")
    def busy(p): raise OSError(errno.EBUSY, "Device or resource busy", p)
    st, msg = remove_empty_dir(d, [root], remover=busy)
    assert st == FAILED and "busy" in msg.lower() and os.path.isdir(d)

def test_folder_that_becomes_non_empty_after_the_check_is_left_alone(tmp_path):
    """Race: the folder is empty at check time, a file appears before removal. The real OS call must refuse."""
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "race"); late = os.path.join(d, "late.txt")
    def racy(p):
        open(late, "wb").write(b"arrived late")
        os.rmdir(p)  # genuine OS call: fails with "directory not empty"
    st, msg = remove_empty_dir(d, [root], remover=racy)
    assert st == SKIPPED and "non-empty" in msg and open(late, "rb").read() == b"arrived late"

def test_folder_that_became_non_empty_between_preview_and_confirm(tmp_path):
    root = mkdir(tmp_path / "root"); d = mkdir(tmp_path / "root" / "later")
    assert check_empty_dir(d, [root])[0] == READY          # preview says "will delete"
    touch(tmp_path / "root" / "later" / "new.txt")         # user adds a file, then confirms
    assert remove_empty_dir(d, [root])[0] == SKIPPED and os.path.isfile(os.path.join(d, "new.txt"))

def test_files_are_never_deleted_across_a_whole_batch(tmp_path):
    root = mkdir(tmp_path / "root")
    files = [touch(tmp_path / "root" / "a" / "1.txt"), touch(tmp_path / "root" / "a" / "b" / "2.bin", b"\x00\x01"),
             touch(tmp_path / "root" / "top.txt")]
    candidates = [mkdir(tmp_path / "root" / n) for n in ("a", "a/b", "e1", "e2/e3", "a/empty")] + files + [root]
    for p in candidates: remove_empty_dir(p, [root])
    assert all(os.path.isfile(f) for f in files)
    assert not os.path.exists(os.path.join(root, "e1")) and not os.path.exists(os.path.join(root, "a", "empty"))
    assert os.path.isdir(os.path.join(root, "e2"))   # parent of the deleted e2/e3 stays (only e2/e3 was named, and it is non-empty-free)

def test_parent_folders_stay_untouched_even_when_they_become_empty(tmp_path):
    root = mkdir(tmp_path / "root"); child = mkdir(tmp_path / "root" / "parent" / "child")
    assert remove_empty_dir(child, [root])[0] == DELETED
    assert os.path.isdir(os.path.join(root, "parent")) and os.path.isdir(root)   # never removed automatically
