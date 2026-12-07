"""Validation of user-selected scan targets (folders and individual files).

The pure functions (`check_scan_root`, `check_scan_file`) raise `PathRejected` and import no web framework, so they
can be unit-tested alone. `validate_scan_root` / `validate_scan_file` wrap them for the API as HTTPException."""
import os


class PathRejected(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _norm(p): return os.path.normcase(os.path.realpath(p))

def _protected():
    roots = [_norm(os.environ[v]) for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData") if os.environ.get(v)]
    if os.name != "nt":
        roots += ["/etc", "/proc", "/sys", "/dev", "/boot", "/bin", "/sbin", "/usr", "/lib", "/root"]
    return roots

def _within(p, root):
    try:
        return os.path.commonpath([p, root]) == root
    except ValueError:
        return False

def _check_common(raw, what):
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise PathRejected(400, f"{what} is required")
    if not os.path.isabs(raw):
        raise PathRejected(400, f"{what} must be an absolute path")

def is_protected(path) -> bool:
    """True for a drive root or anything inside a system folder (Windows, Program Files, /etc, /usr, ...)."""
    p = os.path.realpath(path)
    return os.path.dirname(p) == p or any(_within(os.path.normcase(p), r) for r in _protected())

def check_scan_root(raw) -> str:
    """Return the resolved folder or raise PathRejected. The scan root becomes the deletion scope."""
    _check_common(raw, "root_folder")
    p = os.path.realpath(raw)
    if not os.path.isdir(p):
        raise PathRejected(400, f"Not an existing folder: {raw}")
    if os.path.dirname(p) == p:
        raise PathRejected(403, "Scanning an entire drive root is not allowed; choose a folder")
    if any(_within(os.path.normcase(p), r) for r in _protected()):
        raise PathRejected(403, f"This system folder cannot be scanned: {raw}")
    if not os.access(p, os.R_OK | os.X_OK):
        raise PathRejected(403, f"Permission denied: the folder is not readable: {raw}")
    return p

def check_scan_file(raw) -> str:
    """Return the resolved path of one individually selected regular file, or raise PathRejected."""
    _check_common(raw, "file path")
    if os.path.islink(raw):
        raise PathRejected(400, f"Links are not scanned; select the real file instead: {raw}")
    p = os.path.realpath(raw)
    if not os.path.isfile(p):
        raise PathRejected(400, f"Not an existing file: {raw}")
    if any(_within(os.path.normcase(p), r) for r in _protected()):
        raise PathRejected(403, f"This system file cannot be scanned: {raw}")
    if not os.access(p, os.R_OK):
        raise PathRejected(403, f"Permission denied: the file is not readable: {raw}")
    return p

def _http(fn, raw):
    try:
        return fn(raw)
    except PathRejected as e:
        from fastapi import HTTPException
        raise HTTPException(e.status, e.message)

def validate_scan_root(raw) -> str:
    return _http(check_scan_root, raw)

def validate_scan_file(raw) -> str:
    return _http(check_scan_file, raw)
