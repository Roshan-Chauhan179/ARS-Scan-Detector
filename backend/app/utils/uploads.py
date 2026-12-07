"""Safe naming and policy for files staged through the upload API. Standard library only (testable without the web stack)."""
import os, re, stat, uuid
from typing import Optional

MB = 1024 * 1024
# \Z, not $: "$" also matches before a trailing newline, which would let "<32 hex>\n" through as a batch id.
BATCH_ID = re.compile(r"^[0-9a-f]{32}\Z")
PART_PREFIX = ".part-"
PART_NAME = re.compile(r"^\.part-[0-9a-f]{32}\Z")
# Staged files are only ever read and hashed, never executed. These types are still refused so the workspace
# cannot be used to park programs or scripts, and so the policy is explicit and easy to explain to the user.
BLOCKED_EXTENSIONS = (".exe", ".dll", ".msi", ".bat", ".cmd", ".com", ".scr", ".ps1", ".vbs", ".jar", ".lnk", ".sys")
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
_ILLEGAL = re.compile(r'[<>:"|?*\x00-\x1f]')
MAX_NAME = 180

def clean_name(raw: Optional[str]) -> str:
    """Final file name only: folders in the supplied name are dropped, illegal characters replaced. Raises ValueError."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("file name is required")
    name = re.split(r"[\\/]", raw)[-1]
    name = _ILLEGAL.sub("_", name).strip().rstrip(". ")
    if not name or name in (".", ".."):
        raise ValueError("file name is not valid")
    if len(name) > MAX_NAME:
        stem, ext = os.path.splitext(name)
        name = stem[: MAX_NAME - len(ext)] + ext
    if os.path.splitext(name)[0].split(".")[0].lower() in _RESERVED:
        raise ValueError("this file name is reserved by Windows")
    return name

def blocked_reason(name: str) -> Optional[str]:
    ext = os.path.splitext(name)[1].lower()
    return f"{ext} files are not accepted for upload" if ext in BLOCKED_EXTENSIONS else None

def free_name(directory: str, name: str) -> str:
    """`name`, or `name (2)`, `name (3)` ... when it already exists, so one upload never overwrites another."""
    if not os.path.lexists(os.path.join(directory, name)):
        return name
    stem, ext = os.path.splitext(name)
    for i in range(2, 10_000):
        cand = f"{stem} ({i}){ext}"
        if not os.path.lexists(os.path.join(directory, cand)):
            return cand
    raise ValueError("too many files with the same name")

def new_part_name() -> str:
    """Name for an in-progress upload. Always matches PART_NAME, which is the ONLY kind of name discard_partial will remove."""
    return PART_PREFIX + uuid.uuid4().hex

def discard_partial(directory: str, name: str) -> bool:
    """Remove ONE temporary upload file that this application created, and nothing else. Returns True if a file was removed.

    This is deliberately the only place in the application that deletes a file outright (tests/test_api.py enforces that).
    It exists so a failed or cancelled upload leaves no half-written file in the staging workspace. It can never touch a
    user's own file because it refuses unless ALL of these hold:
      * `name` is exactly ".part-" + 32 lowercase hex characters (so no separators, no "..", no user-chosen names);
      * `directory` is a real directory, not a symlink or junction;
      * the target, looked at without following links, is a plain regular file (not a symlink, directory or device).
    Anything else is left alone and False is returned.
    """
    if not isinstance(name, str) or not PART_NAME.match(name):
        return False
    try:
        if os.path.islink(directory) or not os.path.isdir(directory):
            return False
        target = os.path.join(directory, name)
        if not stat.S_ISREG(os.lstat(target).st_mode):  # lstat: a symlink named .part-... is NOT followed and NOT removed
            return False
        os.unlink(target)
        return True
    except OSError:  # already gone (the normal case after a successful rename) or not removable: never raise from cleanup
        return False
