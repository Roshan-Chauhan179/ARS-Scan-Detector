"""Exact duplicate scanner: size prefilter, then chunked SHA-256 as final proof.

Two files are duplicates if and only if they have the same size and the same SHA-256 digest of their complete
bytes. Names, extensions, folders, timestamps and content type play no part, and there is no similarity,
perceptual-hash or fuzzy matching anywhere in this module. Scan targets ("roots") may be folders, individual
files, or a mix of both."""
import hashlib, os, stat, threading
from . import cleanup
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional

CHUNK = 1024 * 1024

@dataclass
class FileRecord:
    path: str
    size: int
    mtime: float
    sha256: str = ""

@dataclass
class DuplicateGroup:
    sha256: str
    size: int
    files: list = field(default_factory=list)
    suggested_keep: str = ""

@dataclass
class ScanResult:
    total_files: int = 0
    groups: list = field(default_factory=list)
    errors: list = field(default_factory=list)   # (path, message)
    cancelled: bool = False
    total_bytes: int = 0
    roots: list = field(default_factory=list)        # roots actually scanned (after normalization)
    roots_dropped: list = field(default_factory=list)  # (root, reason) e.g. nested inside another root
    ext_stats: dict = field(default_factory=dict)    # extension -> [file_count, total_bytes] for ALL scanned files
    large_files: list = field(default_factory=list)  # (path, size, mtime), at most cleanup.MAX_ITEMS_PER_KIND, biggest first
    large_total: int = 0
    junk_files: list = field(default_factory=list)   # (path, size, mtime, reason)
    junk_total: int = 0
    empty_dirs: list = field(default_factory=list)   # (path, mtime); topmost empty folders only
    empty_total: int = 0
    large_threshold: int = cleanup.DEFAULT_LARGE_BYTES

    @property
    def recoverable_bytes(self) -> int:
        return sum(g.size * (len(g.files) - 1) for g in self.groups)

def hash_file(path: str, cancel: Optional[threading.Event] = None) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            if cancel is not None and cancel.is_set():
                raise InterruptedError("cancelled")
            h.update(chunk)
    return h.hexdigest()

def normalize_roots(roots: Iterable[str]):
    """Resolve, de-duplicate and drop roots nested inside another root, so no file is scanned twice.
    Returns (kept, dropped) where dropped is a list of (root, reason)."""
    resolved, seen = [], set()
    for r in roots:
        real = os.path.realpath(r)
        key = os.path.normcase(real)
        if key in seen:
            continue
        seen.add(key); resolved.append(real)
    kept, dropped = [], []
    for r in resolved:
        nr = os.path.normcase(r)
        parent = next((o for o in resolved if o is not r and nr != os.path.normcase(o) and _is_within(nr, os.path.normcase(o))), None)
        if parent:
            dropped.append((r, f"already covered by {parent}"))
        else:
            kept.append(r)
    return kept, dropped

def _is_within(path: str, root: str) -> bool:
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:  # different drives on Windows
        return False

def is_link(path: str) -> bool:
    """Symlink OR Windows junction. Python's islink() is False for NTFS junctions, which can loop or escape the scan scope."""
    if os.path.islink(path):
        return True
    isjunction = getattr(os.path, "isjunction", None)  # Python 3.12+
    if isjunction is not None:
        return bool(isjunction(path))
    try:  # Python 3.11 fallback: junctions are NTFS mount-point reparse points
        tag = getattr(os.lstat(path), "st_reparse_tag", 0)
        return tag == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)
    except OSError:
        return False

def _walk(roots: Iterable[str], recursive: bool, extensions, excluded, errors):
    excluded = {os.path.normcase(os.path.realpath(e)) for e in excluded}
    for root in roots:
        if os.path.isfile(root):  # an individually selected file is a scan target on its own
            if os.path.normcase(root) in excluded or is_link(root):
                continue
            if not extensions or Path(root).suffix.lower() in extensions:
                yield root
            continue
        for dirpath, dirs, names in os.walk(root, followlinks=False,
                                            onerror=lambda e: errors.append((str(e.filename), str(e)))):
            real = os.path.normcase(os.path.realpath(dirpath))
            dirs[:] = [d for d in dirs
                       if os.path.normcase(os.path.realpath(os.path.join(dirpath, d))) not in excluded
                       and not is_link(os.path.join(dirpath, d))]
            if real in excluded:
                continue
            for n in names:
                p = os.path.join(dirpath, n)
                if is_link(p):
                    continue  # symlinks and junctions skipped: avoids loops and escaping scope
                if extensions and Path(n).suffix.lower() not in extensions:
                    continue
                yield p
            if not recursive:
                break

def scan(roots, recursive=True, extensions=None, excluded=(), cancel=None,
         on_progress: Optional[Callable[[dict], None]] = None,
         large_threshold: int = cleanup.DEFAULT_LARGE_BYTES) -> ScanResult:
    cancel = cancel or threading.Event()
    exts = {e.lower() if e.startswith(".") else "." + e.lower() for e in extensions} if extensions else None
    res = ScanResult()
    roots, res.roots_dropped = normalize_roots(roots)
    res.roots = list(roots)
    res.large_threshold = large_threshold
    by_size = defaultdict(list)
    for p in _walk(roots, recursive, exts, excluded, res.errors):
        if cancel.is_set():
            res.cancelled = True; return res
        try:
            st = os.stat(p)
            by_size[st.st_size].append(FileRecord(p, st.st_size, st.st_mtime))
            res.total_files += 1
            res.total_bytes += st.st_size
            ext = Path(p).suffix.lower()
            e = res.ext_stats.setdefault(ext, [0, 0]); e[0] += 1; e[1] += st.st_size
            if st.st_size >= large_threshold > 0:
                res.large_total += 1; res.large_files.append((p, st.st_size, st.st_mtime))
            reason = cleanup.junk_reason(os.path.basename(p))
            if reason:
                res.junk_total += 1
                if len(res.junk_files) < cleanup.MAX_ITEMS_PER_KIND:
                    res.junk_files.append((p, st.st_size, st.st_mtime, reason))
        except OSError as e:
            res.errors.append((p, str(e)))
    res.large_files.sort(key=lambda x: -x[1]); del res.large_files[cleanup.MAX_ITEMS_PER_KIND:]
    res.empty_dirs, res.empty_total = cleanup.find_empty_dirs(
        [r for r in roots if os.path.isdir(r)], recursive, excluded, res.errors, cancel, limit=cleanup.MAX_ITEMS_PER_KIND)
    if cancel.is_set():
        res.cancelled = True; return res
    candidates = [r for size, rs in by_size.items() if len(rs) > 1 for r in rs]
    by_hash, done = defaultdict(list), 0
    for r in candidates:
        if cancel.is_set():
            res.cancelled = True; return res
        try:
            r.sha256 = hash_file(r.path, cancel)
            st = os.stat(r.path)
            if st.st_size != r.size or st.st_mtime != r.mtime:
                res.errors.append((r.path, "modified during scan; skipped"))
                continue
            by_hash[(r.sha256, r.size)].append(r)
        except InterruptedError:
            res.cancelled = True; return res
        except OSError as e:
            res.errors.append((r.path, str(e)))
        done += 1
        if on_progress:
            on_progress({"processed": done, "to_hash": len(candidates),
                         "current": r.path, "discovered": res.total_files})
    for (h, size), files in by_hash.items():
        if len(files) > 1:
            files.sort(key=lambda f: (f.mtime, len(f.path), f.path))  # oldest copy kept
            res.groups.append(DuplicateGroup(h, size, files, files[0].path))
    return res


def iter_files(roots, recursive=True, extensions=None, excluded=(), errors=None):
    """Public file discovery (same symlink/exclusion rules as scan). Used by the similarity engine."""
    exts = {e.lower() if e.startswith(".") else "." + e.lower() for e in extensions} if extensions else None
    kept, _ = normalize_roots(roots)
    yield from _walk(kept, recursive, exts, excluded, errors if errors is not None else [])
