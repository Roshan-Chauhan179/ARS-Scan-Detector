"""Cross-folder duplicate detection backed by a persistent local index.

The user AUTHORIZES folders (r.s, r.a, Downloads, ...). Every regular file in an authorized folder is hashed with
SHA-256 and recorded in the index: path, name, size, modification time and hash. File CONTENTS are never stored and
nothing is sent anywhere. A later run re-hashes only files whose size or modification time changed, so the index
persists across sessions and restarts. Matching compares hashes only, so folder names and file names do not matter.

Nothing here deletes, moves or modifies a user's file. Removing a folder from the list deletes index rows only.

Standard library only (plus app.core.scanner), so it can be tested without the web stack. Functions take a DB-API
connection (sqlite3 paramstyle). The same tables are created by migration 0005 from SCHEMA, so there is one definition.
"""
import os
import stat
import threading
from collections import defaultdict
from datetime import datetime, timezone
from typing import Callable, Iterable, Optional

from . import scanner

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS library_folders (
        id INTEGER PRIMARY KEY,
        path TEXT NOT NULL,
        path_key TEXT NOT NULL UNIQUE,
        authorized_at TEXT NOT NULL,
        last_indexed_at TEXT,
        file_count INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS library_files (
        id INTEGER PRIMARY KEY,
        folder_id INTEGER NOT NULL REFERENCES library_folders(id) ON DELETE CASCADE,
        path TEXT NOT NULL,
        path_key TEXT NOT NULL UNIQUE,
        filename TEXT NOT NULL,
        extension TEXT NOT NULL DEFAULT '',
        size INTEGER NOT NULL,
        mtime_ns INTEGER NOT NULL,
        sha256 TEXT NOT NULL,
        indexed_at TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS ix_library_files_hash ON library_files (sha256, size)",
    "CREATE INDEX IF NOT EXISTS ix_library_files_folder ON library_files (folder_id)",
]
DROP = ["DROP TABLE IF EXISTS library_files", "DROP TABLE IF EXISTS library_folders"]

KINDS = {
    "photo": {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".svg", ".heic", ".tif", ".tiff"},
    "video": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".m4v"},
    "audio": {".mp3", ".wav", ".aac", ".flac", ".m4a", ".ogg"},
    "PDF": {".pdf"},
    "document": {".doc", ".docx", ".txt", ".rtf", ".odt", ".md"},
    "spreadsheet": {".xls", ".xlsx", ".csv", ".ods"},
    "presentation": {".ppt", ".pptx", ".odp"},
    "archive": {".zip", ".rar", ".7z", ".tar", ".gz"},
}


def kind_of(extension: str) -> str:
    """Friendly noun for messages ('photo', 'PDF', ...). Every other type is simply a 'file'."""
    e = (extension or "").lower()
    return next((k for k, exts in KINDS.items() if e in exts), "file")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _key(path: str) -> str:
    return os.path.normcase(path)


def _rows(conn, sql: str, args: Iterable = ()) -> list:
    cur = conn.cursor()
    try:
        cur.execute(sql, tuple(args))
        cols = [d[0] for d in cur.description] if cur.description else []
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        cur.close()


def _exec(conn, sql: str, args: Iterable = ()) -> None:
    cur = conn.cursor()
    try:
        cur.execute(sql, tuple(args))
    finally:
        cur.close()


def ensure_schema(conn) -> None:
    for stmt in SCHEMA:
        _exec(conn, stmt)
    conn.commit()


def _within(path: str, root: str) -> bool:
    try:
        return os.path.commonpath([_key(path), _key(root)]) == _key(root)
    except ValueError:
        return False


# ---------------------------------------------------------------- authorization

def list_folders(conn) -> list:
    return _rows(conn, "SELECT id, path, authorized_at, last_indexed_at, file_count FROM library_folders ORDER BY id")


def get_folder(conn, folder_id: int) -> Optional[dict]:
    r = _rows(conn, "SELECT id, path, authorized_at, last_indexed_at, file_count FROM library_folders WHERE id=?", (folder_id,))
    return r[0] if r else None


def authorize_folder(conn, path: str) -> dict:
    """Record that the user allowed this (already validated, absolute) folder. Returns the folder row.

    A folder inside an already authorized folder is covered by it, so that folder is returned instead. Authorizing a
    parent of existing folders absorbs them: their rows are dropped and the files are re-indexed under the parent.
    This keeps every file in exactly one folder, so 'another folder' always means a genuinely different location."""
    real = os.path.realpath(path)
    for f in list_folders(conn):
        if _within(real, f["path"]):
            return f
    for f in list_folders(conn):
        if _within(f["path"], real):
            _exec(conn, "DELETE FROM library_files WHERE folder_id=?", (f["id"],))
            _exec(conn, "DELETE FROM library_folders WHERE id=?", (f["id"],))
    _exec(conn, "INSERT INTO library_folders (path, path_key, authorized_at) VALUES (?,?,?)", (real, _key(real), _now()))
    conn.commit()
    return _rows(conn, "SELECT id, path, authorized_at, last_indexed_at, file_count FROM library_folders WHERE path_key=?", (_key(real),))[0]


def remove_folder(conn, folder_id: int) -> bool:
    """Stop using a folder: deletes its index rows only. The folder and its files are never touched."""
    if not get_folder(conn, folder_id):
        return False
    _exec(conn, "DELETE FROM library_files WHERE folder_id=?", (folder_id,))
    _exec(conn, "DELETE FROM library_folders WHERE id=?", (folder_id,))
    conn.commit()
    return True


# ---------------------------------------------------------------- indexing

def index_folder(conn, folder_id: int, cancel: Optional[threading.Event] = None, excluded: Iterable[str] = (),
                 on_progress: Optional[Callable[[dict], None]] = None) -> dict:
    """Bring the index of one authorized folder up to date. Only new or changed files are hashed."""
    folder = get_folder(conn, folder_id)
    if not folder:
        raise LookupError("folder is not authorized")
    root = folder["path"]
    if not os.path.isdir(root):
        raise FileNotFoundError("folder no longer exists")
    cancel = cancel or threading.Event()
    prev = {r["path_key"]: (r["size"], r["mtime_ns"])
            for r in _rows(conn, "SELECT path_key, size, mtime_ns FROM library_files WHERE folder_id=?", (folder_id,))}
    seen, errors = set(), []
    st_out = {"seen": 0, "hashed": 0, "reused": 0, "removed": 0, "errors": 0}
    walk_errors: list = []
    pending = 0
    for p in scanner.iter_files([root], excluded=tuple(excluded), errors=walk_errors):
        if cancel.is_set():
            conn.commit()
            raise InterruptedError("cancelled")
        try:
            st = os.stat(p)
            if not stat.S_ISREG(st.st_mode) or st.st_size == 0:
                continue  # empty files all share one hash; they are not meaningful duplicates
            key = _key(p)
            st_out["seen"] += 1
            if prev.get(key) == (st.st_size, st.st_mtime_ns):
                seen.add(key); st_out["reused"] += 1
                continue
            digest = scanner.hash_file(p, cancel)
            st2 = os.stat(p)
            if (st2.st_size, st2.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
                errors.append((p, "changed while being read; skipped")); continue
            name = os.path.basename(p)
            _exec(conn, """INSERT INTO library_files (folder_id, path, path_key, filename, extension, size, mtime_ns, sha256, indexed_at)
                           VALUES (?,?,?,?,?,?,?,?,?)
                           ON CONFLICT(path_key) DO UPDATE SET folder_id=excluded.folder_id, path=excluded.path, filename=excluded.filename,
                           extension=excluded.extension, size=excluded.size, mtime_ns=excluded.mtime_ns, sha256=excluded.sha256,
                           indexed_at=excluded.indexed_at""",
                  (folder_id, p, key, name, os.path.splitext(name)[1].lower(), st.st_size, st.st_mtime_ns, digest, _now()))
            seen.add(key); st_out["hashed"] += 1; pending += 1
            if pending >= 200:
                conn.commit(); pending = 0
        except InterruptedError:
            conn.commit(); raise
        except OSError as e:
            errors.append((p, e.strerror or type(e).__name__))
        if on_progress and (st_out["seen"] % 25 == 0):
            on_progress(dict(st_out))
    errors.extend((str(fn), msg) for fn, msg in walk_errors)
    gone = [k for k in prev if k not in seen]
    for k in gone:
        _exec(conn, "DELETE FROM library_files WHERE path_key=?", (k,))
    st_out["removed"] = len(gone)
    st_out["errors"] = len(errors)
    count = _rows(conn, "SELECT COUNT(*) AS n FROM library_files WHERE folder_id=?", (folder_id,))[0]["n"]
    _exec(conn, "UPDATE library_folders SET last_indexed_at=?, file_count=? WHERE id=?", (_now(), count, folder_id))
    conn.commit()
    if on_progress:
        on_progress(dict(st_out))
    st_out["error_list"] = errors
    return st_out


# ---------------------------------------------------------------- matching

def _unchanged(path: str, size: int, mtime_ns: int) -> bool:
    """The indexed copy still exists unchanged, so a reported match is current and not a stale index row."""
    try:
        st = os.stat(path)
    except OSError:
        return False
    return st.st_size == size and st.st_mtime_ns == mtime_ns


def _group(digest, size, ext, sources, others) -> dict:
    kind = kind_of(ext)
    first = os.path.basename(os.path.dirname(others[0]["path"])) or others[0]["path"]
    extra = len({os.path.dirname(o["path"]) for o in others}) - 1
    msg = f"Duplicate Found: Same {kind} exists in another folder {first}."
    if extra > 0:
        msg += f" ({extra} more location{'s' if extra > 1 else ''})"
    return {"sha256": digest, "file_size": size, "extension": ext, "kind": kind, "status": "Exact Duplicate Found",
            "message": msg, "copies": len(sources) + len(others), "source_files": sources, "other_files": others}


def matches_for_folder(conn, folder_id: int) -> list:
    """Files in this folder whose exact content also exists in a DIFFERENT authorized folder, grouped by hash.
    Names and folder names are ignored; stale index rows (file gone or changed since indexing) are not reported."""
    rows = _rows(conn, """
        SELECT s.sha256 AS sha, s.size AS size, s.extension AS ext, s.path AS s_path, s.filename AS s_name, s.mtime_ns AS s_mt,
               o.id AS o_id, o.path AS o_path, o.filename AS o_name, o.mtime_ns AS o_mt, f.path AS o_folder
        FROM library_files s
        JOIN library_files o ON o.sha256 = s.sha256 AND o.size = s.size AND o.folder_id <> s.folder_id
        JOIN library_folders f ON f.id = o.folder_id
        WHERE s.folder_id = ? ORDER BY s.sha256, s.path, o.path""", (folder_id,))
    srcs, oths, meta = defaultdict(dict), defaultdict(dict), {}
    for r in rows:
        meta[r["sha"]] = (r["size"], r["ext"])
        if _unchanged(r["s_path"], r["size"], r["s_mt"]):
            srcs[r["sha"]][r["s_path"]] = {"path": r["s_path"], "filename": r["s_name"]}
        if _unchanged(r["o_path"], r["size"], r["o_mt"]):
            oths[r["sha"]][r["o_path"]] = {"path": r["o_path"], "filename": r["o_name"], "folder": r["o_folder"]}
    out = []
    for sha in sorted(meta, key=lambda h: min(srcs[h], default="~")):
        if srcs.get(sha) and oths.get(sha):
            size, ext = meta[sha]
            out.append(_group(sha, size, ext, list(srcs[sha].values()), list(oths[sha].values())))
    return out


def matches_for_files(conn, files: list, cancel: Optional[threading.Event] = None) -> dict:
    """Individually chosen/uploaded files vs the whole index. `files` = [(path_on_disk, display_name)].
    The chosen files are only read (hashed); they are not added to the index."""
    by_hash, skipped = defaultdict(list), []
    for p, display in files:
        try:
            st = os.stat(p)
            if st.st_size == 0:
                skipped.append({"filename": display, "reason": "empty file"}); continue
            by_hash[(scanner.hash_file(p, cancel), st.st_size)].append((p, display))
        except OSError as e:
            skipped.append({"filename": display, "reason": e.strerror or "could not be read"})
    groups = []
    for (digest, size), items in by_hash.items():
        hits = _rows(conn, """SELECT o.path, o.filename, o.size, o.mtime_ns, f.path AS folder FROM library_files o
                              JOIN library_folders f ON f.id=o.folder_id WHERE o.sha256=? AND o.size=? ORDER BY o.path""", (digest, size))
        others = [{"path": h["path"], "filename": h["filename"], "folder": h["folder"]} for h in hits
                  if _unchanged(h["path"], h["size"], h["mtime_ns"])]
        if others:
            ext = os.path.splitext(items[0][1])[1].lower()
            groups.append(_group(digest, size, ext, [{"path": d, "filename": d} for _, d in items], others))
    groups.sort(key=lambda g: g["source_files"][0]["filename"].lower())
    return {"groups": groups, "checked": sum(len(v) for v in by_hash.values()), "skipped": skipped}
