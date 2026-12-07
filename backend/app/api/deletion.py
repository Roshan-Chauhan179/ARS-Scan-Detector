import logging, os, threading
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from app.api.deps import get_db
from app.core.deletion import DeletionError, DeletionService
from app.core.scanner import DuplicateGroup as CoreGroup, FileRecord
from app.models import DeletionRecord, DupGroup, DupGroupFile, File, Scan, utcnow
from app.schemas import (ConfirmOut, DeletionConfirm, DeletionHistory, DeletionRequest, PreviewFile, PreviewOut, ResultItem)
from app.services.stats import reconcile_after_deletion

log = logging.getLogger("smartscan.deletion")
router = APIRouter(prefix="/api/deletion", tags=["deletion"])
_LOCK = threading.Lock()
_STATUS = (("Outside authorized scope", 403), ("Refusing to delete suggested keep", 409),
           ("Selection would remove every copy", 409), ("Explicit confirmation", 400))

def _map(e: DeletionError) -> HTTPException:
    msg = str(e)
    return HTTPException(next((c for p, c in _STATUS if msg.startswith(p)), 400), msg)

def _prepare(db, request, body):
    """Resolve ids to paths server-side; client-supplied paths are never accepted."""
    scan = db.get(Scan, body.scan_id)
    if not scan:
        raise HTTPException(404, "Scan not found")
    if scan.scan_status != "completed":
        raise HTTPException(409, "Only completed scans can be used for deletion")
    files = db.scalars(select(File).where(File.scan_id == scan.id, File.id.in_(body.file_ids))).all()
    if len(files) != len(body.file_ids):
        raise HTTPException(404, "One or more file ids do not belong to this scan")
    groups = []
    for g in db.scalars(select(DupGroup).where(DupGroup.scan_id == scan.id).options(selectinload(DupGroup.members))):
        recs = [FileRecord(os.path.abspath(m.file.file_path), m.file.file_size, 0.0, m.file.sha256_hash) for m in g.members]
        keep = next((os.path.abspath(m.file.file_path) for m in g.members if m.suggested_keep), "")
        groups.append(CoreGroup(g.sha256_hash, g.file_size, recs, keep))
    svc = DeletionService(scan.root_folders, groups, trash=request.app.state.trash)  # None -> send2trash
    return scan, files, svc

@router.post("/preview", response_model=PreviewOut)
def preview(body: DeletionRequest, request: Request, db=Depends(get_db)):
    scan, files, svc = _prepare(db, request, body)
    try:
        p = svc.preview([os.path.abspath(f.file_path) for f in files])
    except DeletionError as e:
        raise _map(e)
    return PreviewOut(scan_id=scan.id, count=p["count"], total_bytes=p["total_bytes"],
                      files=[PreviewFile(file_id=f.id, filename=f.filename, file_path=f.file_path, file_size=f.file_size)
                             for f in files])

@router.post("/confirm", response_model=ConfirmOut)
def confirm(body: DeletionConfirm, request: Request, db=Depends(get_db)):
    if body.confirm is not True:
        raise HTTPException(400, "Explicit confirmation required")
    scan, files, svc = _prepare(db, request, body)
    paths = [os.path.abspath(f.file_path) for f in files]
    with _LOCK:
        try:
            outcomes = svc.confirm(paths, True)
        except DeletionError as e:
            raise _map(e)
        by_path = {os.path.abspath(f.file_path): f for f in files}
        now, ok_ids, results = utcnow(), [], []
        for o in outcomes:
            f = by_path[o.path]
            db.add(DeletionRecord(scan_id=scan.id, file_path=f.file_path, original_hash=f.sha256_hash, file_size=f.file_size,
                                  deletion_status="moved_to_recycle_bin" if o.ok else "failed",
                                  moved_to_recycle_bin_at=now if o.ok else None, error_message=None if o.ok else o.message))
            results.append(ResultItem(file_id=f.id, file_path=f.file_path, success=o.ok, message=o.message))
            if o.ok:
                ok_ids.append(f.id)
        if ok_ids:
            reconcile_after_deletion(db, scan, ok_ids)
        db.commit()
    log.info("deletion scan=%s requested=%d succeeded=%d failed=%d", scan.id, len(paths), len(ok_ids), len(paths) - len(ok_ids))
    return ConfirmOut(scan_id=scan.id, requested=len(paths), succeeded=len(ok_ids), failed=len(paths) - len(ok_ids),
                      results=results, scan=scan)

@router.get("/history", response_model=DeletionHistory)
def history(scan_id: int | None = None, limit: int = Query(25, ge=1, le=200), offset: int = Query(0, ge=0),
            db=Depends(get_db)):
    q = select(DeletionRecord)
    if scan_id is not None:
        q = q.where(DeletionRecord.scan_id == scan_id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    items = db.scalars(q.order_by(DeletionRecord.id.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": items}
