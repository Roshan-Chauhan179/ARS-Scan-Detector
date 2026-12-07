"""Cross-folder duplicate detection API (local index of user-authorized folders). See app/core/library.py.

Privacy: only paths, names, sizes and hashes are stored, in the local database; file contents are never stored or sent.
Safety: no endpoint here deletes, moves or modifies a user file. Folders are scanned only after the user authorizes them."""
import logging, threading
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from app.api.uploads import _batch_dir, _root as _upload_root
from app.core import library as lib
from app.utils import local, uploads as pol
from app.utils.paths import validate_scan_root

log = logging.getLogger("smartscan.library")
router = APIRouter(prefix="/api/library", tags=["library"])


class AuthorizeIn(BaseModel):
    path: str = Field(min_length=1, max_length=2048)
    authorize: bool = False  # must be true: the user explicitly allowed ARS to read this folder


class IndexIn(BaseModel):
    folder_ids: Optional[list[int]] = None  # default: every authorized folder


class CheckUploadIn(BaseModel):
    batch_id: str


class _Jobs:
    """One background indexing job at a time (it uses its own DB connection). State is polled by the UI."""
    def __init__(self, engine):
        self.engine, self.lock, self.cancel = engine, threading.Lock(), threading.Event()
        self.state = {"status": "idle", "current_folder_id": None, "done_folders": 0, "total_folders": 0, "progress": {}, "errors": [], "message": ""}

    def snapshot(self):
        with self.lock:
            return {**self.state, "errors": list(self.state["errors"])[:50]}

    def _set(self, **kw):
        with self.lock:
            self.state.update(kw)

    def start(self, folder_ids, excluded):
        with self.lock:
            if self.state["status"] == "running":
                raise HTTPException(409, "Indexing is already running")
            self.cancel = threading.Event()
            self.state = {"status": "running", "current_folder_id": None, "done_folders": 0, "total_folders": len(folder_ids), "progress": {}, "errors": [], "message": ""}
        threading.Thread(target=self._run, args=(list(folder_ids), list(excluded), self.cancel), daemon=True).start()

    def _run(self, ids, excluded, cancel):
        conn = self.engine.raw_connection()
        status, msg = "completed", ""
        try:
            for fid in ids:
                self._set(current_folder_id=fid, progress={})
                try:
                    res = lib.index_folder(conn, fid, cancel=cancel, excluded=excluded, on_progress=lambda p: self._set(progress=p))
                    with self.lock:
                        self.state["errors"] += [{"path": p, "message": m} for p, m in res.get("error_list", [])]
                except InterruptedError:
                    status, msg = "cancelled", "Indexing was cancelled"; break
                except (LookupError, FileNotFoundError) as e:
                    with self.lock:
                        self.state["errors"].append({"path": "", "message": str(e)})
                self._set(done_folders=self.state["done_folders"] + 1)
        except Exception:
            log.exception("library indexing failed"); status, msg = "failed", "Indexing failed; see the application log."
        finally:
            conn.close()
            self._set(status=status, message=msg, current_folder_id=None)


def _jobs(request: Request) -> _Jobs:
    app = request.app
    if not hasattr(app.state, "library_jobs"):
        app.state.library_jobs = _Jobs(app.state.engine)
    return app.state.library_jobs


def _excluded(request: Request):
    """The app's own staging/data folders are never indexed (otherwise uploaded copies would match themselves)."""
    return [str(_upload_root(request)), str(local.data_dir())]


def _conn(request: Request):
    return request.app.state.engine.raw_connection()


@router.get("/folders")
def folders(request: Request):
    c = _conn(request)
    try:
        return {"items": lib.list_folders(c)}
    finally:
        c.close()


@router.post("/folders", status_code=201)
def authorize(body: AuthorizeIn, request: Request):
    if not body.authorize:
        raise HTTPException(400, "Folders are only scanned after you authorize them (authorize: true)")
    real = validate_scan_root(body.path)  # same rules as every scan: absolute, existing, readable, not a system folder or drive root
    c = _conn(request)
    try:
        return lib.authorize_folder(c, real)
    finally:
        c.close()


@router.delete("/folders/{folder_id}")
def forget(folder_id: int, request: Request):
    """Removes the folder from the index only. The folder and its files are not touched."""
    c = _conn(request)
    try:
        if not lib.remove_folder(c, folder_id):
            raise HTTPException(404, "Folder not found")
        return {"removed": folder_id}
    finally:
        c.close()


@router.post("/index", status_code=202)
def index(request: Request, body: IndexIn | None = None):
    c = _conn(request)
    try:
        known = {f["id"] for f in lib.list_folders(c)}
    finally:
        c.close()
    ids = [i for i in (body.folder_ids if body and body.folder_ids else sorted(known)) if i in known]
    if not ids:
        raise HTTPException(400, "No authorized folders to index")
    _jobs(request).start(ids, _excluded(request))
    return _jobs(request).snapshot()


@router.post("/index/cancel")
def cancel(request: Request):
    _jobs(request).cancel.set()
    return {"status": "cancelling"}


@router.get("/status")
def status(request: Request):
    return _jobs(request).snapshot()


@router.get("/folders/{folder_id}/matches")
def matches(folder_id: int, request: Request, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    """Files in this folder that have an identical copy (same SHA-256) in a different authorized folder."""
    c = _conn(request)
    try:
        folder = lib.get_folder(c, folder_id)
        if not folder:
            raise HTTPException(404, "Folder not found")
        groups = lib.matches_for_folder(c, folder_id)
        others = sum(1 for f in lib.list_folders(c) if f["id"] != folder_id)
        return {"folder": folder, "total": len(groups), "items": groups[offset:offset + limit], "compared_folders": others,
                "indexed": folder["last_indexed_at"] is not None}
    finally:
        c.close()


@router.post("/check-upload")
def check_upload(body: CheckUploadIn, request: Request):
    """Individually chosen files or a dropped folder (already staged by /api/uploads) vs every indexed folder."""
    d = _batch_dir(request, body.batch_id)
    files = [(str(p), p.name) for p in sorted(d.iterdir()) if p.is_file() and not p.name.startswith(pol.PART_PREFIX)]
    c = _conn(request)
    try:
        res = lib.matches_for_files(c, files)
        return {**res, "total": len(res["groups"]), "indexed_folders": len(lib.list_folders(c))}
    finally:
        c.close()
