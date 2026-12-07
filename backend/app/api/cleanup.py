"""Large files, temporary/junk files and empty folders found by a scan.

Reading is free; removal is two explicit steps (preview, then confirm with confirm=true). Items are resolved from
the database by id, so the client can never name an arbitrary path. Every item is re-validated against the live disk
and the scanned folders immediately before it is moved to the Recycle Bin. Nothing is ever permanently deleted."""
import json, logging, os, threading
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from app.api.deps import get_db
from app.core import cleanup as core
from app.core import empty_dirs
from app.models import CleanupItem, DeletionRecord, DupGroupFile, File, Scan, utcnow
from app.schemas import (CleanupConfirm, CleanupConfirmOut, CleanupItemOut, CleanupKindSummary, CleanupList, CleanupPreview,
                         CleanupPreviewItem, CleanupRequest, CleanupResultItem, CleanupSummary, EmptyFolderDeleteOut, EmptyFolderPreview, EmptyFolderResult)
from app.services.stats import reconcile_after_deletion

log = logging.getLogger("smartscan.cleanup")
router = APIRouter(prefix="/api/cleanup", tags=["cleanup"])
_LOCK = threading.Lock()

def _scan(db, scan_id):
    """The requested scan or the latest completed one (None when there is none)."""
    if scan_id is None:
        return db.scalars(select(Scan).where(Scan.scan_status == "completed").order_by(Scan.id.desc()).limit(1)).first()
    s = db.get(Scan, scan_id)
    if not s:
        raise HTTPException(404, "Scan not found")
    return s

def _threshold(scan) -> int:
    try:
        return int(json.loads(scan.options_json or "{}").get("large_file_mb", 100)) * core.MB
    except (ValueError, TypeError):
        return core.DEFAULT_LARGE_BYTES

def _out(i: CleanupItem) -> CleanupItemOut:
    mod = datetime.fromtimestamp(i.mtime, timezone.utc).replace(tzinfo=None) if i.mtime else None
    return CleanupItemOut(id=i.id, kind=i.kind, filename=i.filename, path=i.path, size=i.size, reason=i.reason, modified_at=mod)

@router.get("/summary", response_model=CleanupSummary)
def summary(scan_id: int | None = None, db=Depends(get_db)):
    s = _scan(db, scan_id)
    zero = CleanupKindSummary(count=0, bytes=0)
    if s is None:
        return CleanupSummary(scan_id=None, has_data=False, large_threshold_bytes=core.DEFAULT_LARGE_BYTES,
                              large=zero, junk=zero, empty_folder=zero)
    rows = {k: CleanupKindSummary(count=int(c), bytes=int(b)) for k, c, b in db.execute(
        select(CleanupItem.kind, func.count(CleanupItem.id), func.coalesce(func.sum(CleanupItem.size), 0))
        .where(CleanupItem.scan_id == s.id).group_by(CleanupItem.kind))}
    return CleanupSummary(scan_id=s.id, has_data=s.scan_status == "completed", large_threshold_bytes=_threshold(s),
                          large=rows.get("large", zero), junk=rows.get("junk", zero), empty_folder=rows.get("empty_folder", zero))

@router.get("/items", response_model=CleanupList)
def list_items(kind: str = Query(..., pattern="^(large|junk|empty_folder)$"), scan_id: int | None = None,
               q: str | None = Query(None, max_length=200), sort: str = Query("size", pattern="^(size|name|path)$"),
               limit: int = Query(25, ge=1, le=200), offset: int = Query(0, ge=0), db=Depends(get_db)):
    s = _scan(db, scan_id)
    if s is None:
        return CleanupList(scan_id=None, kind=kind, total=0, total_bytes=0, items=[])
    cond = [CleanupItem.scan_id == s.id, CleanupItem.kind == kind]
    if q:
        esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        cond.append(CleanupItem.path.ilike(f"%{esc}%", escape="\\"))
    total, total_bytes = db.execute(select(func.count(CleanupItem.id), func.coalesce(func.sum(CleanupItem.size), 0))
                                    .where(*cond)).one()
    order = {"size": (CleanupItem.size.desc(), CleanupItem.id), "name": (func.lower(CleanupItem.filename), CleanupItem.id),
             "path": (func.lower(CleanupItem.path), CleanupItem.id)}[sort]
    rows = db.scalars(select(CleanupItem).where(*cond).order_by(*order).limit(limit).offset(offset)).all()
    return CleanupList(scan_id=s.id, kind=kind, total=int(total), total_bytes=int(total_bytes), items=[_out(i) for i in rows])

def _prepare(db, body: CleanupRequest):
    scan = db.get(Scan, body.scan_id)
    if not scan:
        raise HTTPException(404, "Scan not found")
    if scan.scan_status != "completed":
        raise HTTPException(409, "Only completed scans can be used for removal")
    items = db.scalars(select(CleanupItem).where(CleanupItem.scan_id == scan.id, CleanupItem.id.in_(body.item_ids))
                       .order_by(CleanupItem.id)).all()
    if len(items) != len(body.item_ids):
        raise HTTPException(404, "One or more items do not belong to this scan")
    return scan, items

def _check(scan, item):
    return core.validate_item(item.kind, item.path, scan.root_folders, item.size, item.mtime)

@router.post("/preview", response_model=CleanupPreview)
def preview(body: CleanupRequest, db=Depends(get_db)):
    """Read-only. Shows exactly what would be moved and which items would be skipped, and why."""
    scan, items = _prepare(db, body)
    out = []
    for i in items:
        ok, why = _check(scan, i)
        out.append(CleanupPreviewItem(id=i.id, kind=i.kind, path=i.path, size=i.size, will_move=ok, problem=None if ok else why))
    movable = [o for o in out if o.will_move]
    return CleanupPreview(scan_id=scan.id, count=len(out), will_move=len(movable), skipped=len(out) - len(movable),
                          total_bytes=sum(o.size for o in movable), items=out)

@router.post("/confirm", response_model=CleanupConfirmOut)
def confirm(body: CleanupConfirm, request: Request, db=Depends(get_db)):
    if body.confirm is not True:
        raise HTTPException(400, "Explicit confirmation required")
    scan, items = _prepare(db, body)
    trash = request.app.state.trash
    if trash is None:
        from send2trash import send2trash as trash
    results, done_ids, done_paths = [], [], []
    with _LOCK:
        for i in items:
            ok, why = _check(scan, i)
            if ok:
                try:
                    trash(i.path)
                except Exception as e:  # send2trash raises OSError subclasses; anything else must not abort the batch
                    ok, why = False, f"could not move to Recycle Bin: {getattr(e, 'strerror', None) or e}"
                else:
                    why = "moved to Recycle Bin"
            db.add(DeletionRecord(scan_id=scan.id, file_path=i.path, original_hash="", file_size=i.size,
                                  deletion_status="moved_to_recycle_bin" if ok else "failed",
                                  moved_to_recycle_bin_at=utcnow() if ok else None, error_message=None if ok else why))
            results.append(CleanupResultItem(id=i.id, path=i.path, success=ok, message=why))
            if ok:
                done_ids.append(i.id); done_paths.append(i.path)
        if done_ids:
            for it in items:
                if it.id in done_ids:
                    db.delete(it)
            # A moved file may also belong to a duplicate group: keep those groups consistent.
            stale = db.scalars(select(File.id).where(File.scan_id == scan.id, File.file_path.in_(done_paths))).all()
            if stale:
                reconcile_after_deletion(db, scan, list(stale))
        db.commit()
    log.info("cleanup scan=%s requested=%d moved=%d", scan.id, len(items), len(done_ids))
    return CleanupConfirmOut(scan_id=scan.id, requested=len(items), succeeded=len(done_ids),
                             failed=len(items) - len(done_ids), results=results)


# ---- Empty folders: real removal of genuinely empty folders (one atomic empty-directory removal each; never files, never recursive) ----

def _prepare_empty(db, body: CleanupRequest):
    """Folder ids are resolved from the database; a path sent by the client is never accepted."""
    scan, items = _prepare(db, body)
    if any(i.kind != core.KIND_EMPTY for i in items):
        raise HTTPException(400, "Only empty-folder items can be removed here")
    return scan, items

@router.post("/empty-folders/preview", response_model=EmptyFolderPreview)
def empty_folders_preview(body: CleanupRequest, db=Depends(get_db)):
    """Read-only. Re-checks every selected folder on the live disk; nothing is removed."""
    scan, items = _prepare_empty(db, body)
    out = []
    for i in items:
        state, msg = empty_dirs.check_empty_dir(i.path, scan.root_folders)
        out.append(EmptyFolderResult(id=i.id, path=i.path, status=state, message=msg or "empty; can be deleted"))
    n = lambda st: sum(1 for o in out if o.status == st)
    return EmptyFolderPreview(scan_id=scan.id, count=len(out), will_delete=n(empty_dirs.READY),
                              skipped=n(empty_dirs.SKIPPED), failed=n(empty_dirs.FAILED), items=out)

@router.post("/empty-folders/delete", response_model=EmptyFolderDeleteOut)
def empty_folders_delete(body: CleanupConfirm, db=Depends(get_db)):
    """Permanently removes each selected folder that is STILL completely empty. Each folder is handled on its own:
    one failure never stops the others. Files and non-empty folders are never touched."""
    if body.confirm is not True:
        raise HTTPException(400, "Explicit confirmation required")
    scan, items = _prepare_empty(db, body)
    results, gone = [], []
    with _LOCK:
        for i in items:
            state, msg = empty_dirs.remove_empty_dir(i.path, scan.root_folders)
            results.append(EmptyFolderResult(id=i.id, path=i.path, status=state, message=msg))
            if state == empty_dirs.DELETED or msg == "no longer exists":
                gone.append(i)  # either way the folder is no longer on disk, so it leaves the list
            db.add(DeletionRecord(scan_id=scan.id, file_path=i.path, original_hash="", file_size=0,
                                  deletion_status="empty_folder_deleted" if state == empty_dirs.DELETED else "failed",
                                  moved_to_recycle_bin_at=None, error_message=None if state == empty_dirs.DELETED else f"{state}: {msg}"))
        for i in gone:
            db.delete(i)
        db.commit()
    n = lambda st: sum(1 for r in results if r.status == st)
    log.info("empty folders scan=%s processed=%d deleted=%d skipped=%d failed=%d", scan.id, len(results),
             n(empty_dirs.DELETED), n(empty_dirs.SKIPPED), n(empty_dirs.FAILED))
    return EmptyFolderDeleteOut(scan_id=scan.id, processed=len(results), deleted=n(empty_dirs.DELETED),
                                skipped=n(empty_dirs.SKIPPED), failed=n(empty_dirs.FAILED), results=results)
