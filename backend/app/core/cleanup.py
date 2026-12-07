"""Cleanup detectors: large files, temporary/junk files and empty folders, plus safe re-validation before removal.

Pure standard library. Nothing here deletes anything; removal is done by the API layer through the Recycle Bin
after the user confirms, and only after `validate_item` re-checks the path against the scan scope and its state."""
import os
from pathlib import Path

MB = 1024 * 1024
DEFAULT_LARGE_BYTES = 100 * MB
MAX_ITEMS_PER_KIND = 5000  # stored per scan and kind; the true total is still counted and reported

KIND_LARGE, KIND_JUNK, KIND_EMPTY = "large", "junk", "empty_folder"
KINDS = (KIND_LARGE, KIND_JUNK, KIND_EMPTY)

# Names that are never user content: OS thumbnail caches, folder settings, editor/Office lock files.
JUNK_NAMES = {
    "thumbs.db": "Windows thumbnail cache", "ehthumbs.db": "Windows thumbnail cache",
    "desktop.ini": "Windows folder settings", ".ds_store": "macOS folder metadata",
}
# Extensions that mean "temporary, partial or backup copy". Deliberately excludes .log and .cache: those can matter.
JUNK_EXTS = {
    ".tmp": "Temporary file", ".temp": "Temporary file", ".crdownload": "Unfinished browser download",
    ".part": "Unfinished download", ".partial": "Unfinished download", ".bak": "Backup copy", ".old": "Old copy",
    ".swp": "Editor swap file", ".swo": "Editor swap file", ".chk": "Disk-check fragment", ".dmp": "Crash dump",
}

def junk_reason(filename: str):
    """Why a file name looks temporary/junk, or None. Matching is on the name only, never on contents."""
    low = filename.lower()
    if low in JUNK_NAMES:
        return JUNK_NAMES[low]
    if low.startswith("~$"):
        return "Office lock file"
    if low.startswith(".~lock.") and low.endswith("#"):
        return "LibreOffice lock file"
    if low.endswith("~") and len(low) > 1:
        return "Editor backup file"
    return JUNK_EXTS.get(Path(low).suffix)

def is_link(path: str) -> bool:
    """Symlink or Windows junction; such entries are never followed, reported or removed."""
    if os.path.islink(path):
        return True
    isjunction = getattr(os.path, "isjunction", None)
    return bool(isjunction(path)) if isjunction else False

def _norm(p: str) -> str:
    return os.path.normcase(os.path.realpath(p))

def find_empty_dirs(roots, recursive=True, excluded=(), errors=None, cancel=None, limit=None):
    """Topmost empty folders under the roots as (path, mtime). A folder is empty when it holds no files and no
    links, and every sub-folder is itself empty; only the topmost one of such a tree is reported, because moving it
    removes the rest. A scan root is never reported. Unreadable folders count as NOT empty (never guessed).
    Returns (items, total_found)."""
    errors = errors if errors is not None else []
    skip = {_norm(e) for e in excluded}
    found: list = []
    state = {"total": 0}

    def record(path):
        state["total"] += 1
        if limit is None or len(found) < limit:
            try:
                found.append((path, os.stat(path).st_mtime))
            except OSError:
                found.append((path, 0.0))

    def visit(path, is_root=False) -> bool:
        """True when the folder is empty. Reports empty children of a non-empty folder."""
        if cancel is not None and cancel.is_set():
            return False
        try:
            entries = list(os.scandir(path))
        except OSError as e:
            errors.append((path, f"could not read folder: {e.strerror or e}"))
            return False
        empty, empty_children = True, []
        for e in entries:
            try:
                if e.is_symlink() or is_link(e.path) or not e.is_dir(follow_symlinks=False) or _norm(e.path) in skip:
                    empty = False
                elif visit(e.path):
                    empty_children.append(e.path)
                else:
                    empty = False
            except (OSError, RecursionError):
                empty = False
        if not empty or is_root:  # a scan root is never reported itself, but its empty children are
            for c in empty_children:
                record(c)
        return empty

    for root in roots:
        if recursive:
            visit(root, is_root=True)
        else:
            try:
                for e in os.scandir(root):
                    if e.is_dir(follow_symlinks=False) and not is_link(e.path) and _norm(e.path) not in skip \
                            and not any(True for _ in os.scandir(e.path)):
                        record(e.path)
            except OSError as e:
                errors.append((root, f"could not read folder: {e.strerror or e}"))
    return found, state["total"]

def tree_is_empty(path: str) -> bool:
    """True only if `path` is a real folder containing nothing but (nested) empty folders."""
    if is_link(path) or not os.path.isdir(path):
        return False
    try:
        for dirpath, dirs, files in os.walk(path, followlinks=False):
            if files or any(is_link(os.path.join(dirpath, d)) for d in dirs):
                return False
    except OSError:
        return False
    return True

def inside_scope(path: str, roots) -> bool:
    """Strictly inside a root (the root itself does not count), compared after resolving links."""
    p = _norm(path)
    for r in roots:
        rr = _norm(r)
        try:
            if p != rr and os.path.commonpath([p, rr]) == rr:
                return True
        except ValueError:
            continue
    return False

def validate_item(kind: str, path: str, roots, size: int = 0, mtime: float = 0.0):
    """Re-check one stored finding against the live disk. Returns (ok, message). Never raises, never modifies."""
    if kind not in KINDS:
        return False, "unknown item type"
    if not os.path.isabs(path):
        return False, "not an absolute path"
    if not inside_scope(path, roots):
        return False, "outside the folders that were scanned"
    if not os.path.lexists(path):
        return False, "no longer exists"
    if is_link(path):
        return False, "is a link; links are never removed"
    try:
        if kind == KIND_EMPTY:
            return (True, "") if tree_is_empty(path) else (False, "folder is no longer empty")
        if not os.path.isfile(path):
            return False, "not a regular file"
        st = os.stat(path)
        if st.st_size != size or (mtime and st.st_mtime != mtime):
            return False, "changed since the scan"
        if kind == KIND_JUNK and junk_reason(os.path.basename(path)) is None:
            return False, "no longer matches a junk pattern"
        return True, ""
    except OSError as e:
        return False, f"inaccessible: {e.strerror or e}"
