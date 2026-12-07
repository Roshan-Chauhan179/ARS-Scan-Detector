"""Removal of genuinely empty folders. Pure standard library; the only destructive call is one directory-removal call.

That call is atomic and can only remove a folder that has NO entries, so even if a file appears between the check and
the removal, the OS refuses and nothing is lost. This module never deletes files, never removes a folder recursively,
never removes a parent, a scan root, a drive root or a system folder, and never follows links.

A folder is "genuinely empty" here only if it has no entries at all: not one file and not one subfolder. (The scanner
also reports folders that hold only empty subfolders; those are skipped here, because removing them would mean
removing the subfolders too.)"""
import errno, os
from . import cleanup
from app.utils.paths import is_protected

READY, DELETED, SKIPPED, FAILED = "ready", "deleted", "skipped", "failed"
_REPARSE = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT (junctions, symlinks, mount points on Windows)

def _is_reparse(path: str) -> bool:
    try:
        return bool(getattr(os.lstat(path), "st_file_attributes", 0) & _REPARSE)
    except OSError:
        return False

def check_empty_dir(path, roots):
    """Read-only. Returns (state, message): READY if the folder may be removed right now, otherwise SKIPPED or FAILED
    with the reason. Never modifies anything and never raises."""
    try:
        if not isinstance(path, str) or not path or "\x00" in path or not os.path.isabs(path):
            return SKIPPED, "not an absolute path"
        if ".." in path.replace("\\", "/").split("/"):
            return SKIPPED, "path traversal is not allowed"
        ap = os.path.abspath(path)
        if os.path.dirname(ap) == ap:
            return SKIPPED, "drive roots are never removed"
        if is_protected(ap):
            return SKIPPED, "system folders are never removed"
        if not cleanup.inside_scope(ap, roots):  # strictly inside; a scanned folder itself never counts
            return SKIPPED, "outside the folders that were scanned"
        if not os.path.lexists(ap):
            return SKIPPED, "no longer exists"
        if cleanup.is_link(ap) or _is_reparse(ap):
            return SKIPPED, "is a link or reparse point; links are never removed"
        if os.path.normcase(os.path.realpath(ap)) != os.path.normcase(ap):
            return SKIPPED, "path passes through a link; refusing"
        if not os.path.isdir(ap):
            return SKIPPED, "not a folder"
        try:
            with os.scandir(ap) as it:
                if any(True for _ in it):
                    return SKIPPED, "contains files or folders; only completely empty folders are removed"
        except PermissionError:
            return FAILED, "permission denied: the folder cannot be read"
        except OSError as e:
            return FAILED, f"inaccessible: {e.strerror or 'unknown error'}"
        return READY, ""
    except (OSError, ValueError) as e:
        return FAILED, f"could not be checked: {getattr(e, 'strerror', None) or 'unknown error'}"

def remove_empty_dir(path, roots, remover=None):
    """Re-checks the folder, then removes exactly that one empty folder with a single empty-directory removal. Returns (state, message).
    `remover` is injectable only so tests can simulate OS errors; production always uses the OS call."""
    state, msg = check_empty_dir(path, roots)
    if state != READY:
        return state, msg
    try:
        (remover or os.rmdir)(os.path.abspath(path))  # the ONLY deletion call in the app besides discard_partial
    except FileNotFoundError:
        return SKIPPED, "no longer exists"
    except PermissionError:
        return FAILED, "permission denied: the folder could not be removed"
    except OSError as e:
        if e.errno in (errno.ENOTEMPTY, errno.EEXIST) or getattr(e, "winerror", None) == 145:
            return SKIPPED, "became non-empty before removal; left untouched"
        return FAILED, f"could not be removed: {e.strerror or 'unknown error'}"
    return DELETED, "deleted"
