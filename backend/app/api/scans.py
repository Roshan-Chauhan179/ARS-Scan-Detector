import asyncio, json, logging, os, time
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from app.api.deps import get_db
from app.models import Scan, ScanError, ScanRoot, utcnow
from app.schemas import CancelOut, ScanCreate, ScanErrorOut, ScanList, ScanOut
from app.utils.paths import validate_scan_file, validate_scan_root

log = logging.getLogger("smartscan.api")
router = APIRouter(prefix="/api/scans", tags=["scans"])
TERMINAL = {"completed", "cancelled", "failed"}

def _get(db, scan_id) -> Scan:
    s = db.get(Scan, scan_id)
    if not s:
        raise HTTPException(404, "Scan not found")
    return s

@router.post("", response_model=ScanOut, status_code=202)
def create_scan(body: ScanCreate, request: Request, db=Depends(get_db)):
    mgr = request.app.state.manager
    requested = ([body.root_folder] if body.root_folder else []) + body.root_folders
    roots = []
    for raw in requested:  # every folder is validated; one bad folder rejects the whole request
        r = validate_scan_root(raw)
        if r not in roots:
            roots.append(r)
    for raw in body.files:  # individually selected files; same rule: one bad path rejects the whole request
        f = validate_scan_file(raw)
        if f not in roots:
            roots.append(f)
    root = roots[0]
    excluded = [os.path.abspath(d) for d in body.excluded_dirs]
    default_name = (os.path.basename(root) or root) + (f" +{len(roots) - 1} more" if len(roots) > 1 else "")
    # Files and folders are stored the same way (one ScanRoot each): a file's "scope" is the file itself.
    scan = Scan(scan_name=body.scan_name or default_name, root_folder=root, scan_status="running",
                started_at=utcnow(), options_json=json.dumps({"recursive": body.recursive, "extensions": body.extensions,
                                                              "excluded_dirs": excluded,
                                                              "large_file_mb": body.large_file_mb}))
    scan.roots = [ScanRoot(path=r, position=i) for i, r in enumerate(roots)]
    db.add(scan); db.commit(); db.refresh(scan)
    mgr.start(scan.id, roots, body.recursive, body.extensions, excluded, body.large_file_mb * 1024 * 1024)
    log.info("scan %s started", scan.id)
    return scan

@router.get("", response_model=ScanList)
def list_scans(limit: int = Query(25, ge=1, le=200), offset: int = Query(0, ge=0), status: str | None = None,
               db=Depends(get_db)):
    q = select(Scan)
    if status:
        q = q.where(Scan.scan_status == status)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    items = db.scalars(q.order_by(Scan.id.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": items}

@router.get("/{scan_id}", response_model=ScanOut)
def get_scan(scan_id: int, db=Depends(get_db)):
    return _get(db, scan_id)

@router.get("/{scan_id}/errors", response_model=list[ScanErrorOut])
def scan_errors(scan_id: int, db=Depends(get_db)):
    _get(db, scan_id)
    return db.scalars(select(ScanError).where(ScanError.scan_id == scan_id).order_by(ScanError.id)).all()

@router.post("/{scan_id}/cancel", response_model=CancelOut, status_code=202)
def cancel_scan(scan_id: int, request: Request, db=Depends(get_db)):
    _get(db, scan_id)
    if not request.app.state.manager.cancel(scan_id):
        raise HTTPException(409, "Scan is not running")
    log.info("scan %s cancel requested", scan_id)
    return {"scan_id": scan_id, "status": "cancelling"}

def _snapshot(app, scan_id):
    rt = app.state.manager.get(scan_id)
    if rt and not rt.done.is_set():
        p = rt.progress
        pct = round(p["processed"] * 100 / p["to_hash"], 1) if p["to_hash"] else None
        return {"scan_id": scan_id, "status": "cancelling" if rt.cancel.is_set() else "running", "phase": p["phase"],
                "files_discovered": p["files_discovered"], "files_processed": p["processed"],
                "files_to_hash": p["to_hash"], "current_file": p["current_file"], "percent": pct,
                "elapsed_seconds": round(time.monotonic() - rt.started, 1)}
    with app.state.session_factory() as db:
        s = db.get(Scan, scan_id)
        el = (s.completed_at - s.started_at).total_seconds() if s and s.completed_at and s.started_at else None
        return {"scan_id": scan_id, "status": s.scan_status, "phase": "done", "files_discovered": s.total_files,
                "duplicate_groups": s.duplicate_groups, "recoverable_bytes": s.recoverable_bytes,
                "percent": 100.0 if s.scan_status == "completed" else None, "elapsed_seconds": el}

@router.get("/{scan_id}/progress")
async def progress(scan_id: int, request: Request, db=Depends(get_db)):
    _get(db, scan_id)
    app = request.app
    async def events():
        while not await request.is_disconnected():
            snap = _snapshot(app, scan_id)
            yield f"event: progress\ndata: {json.dumps(snap)}\n\n"
            if snap["status"] in TERMINAL:
                break
            await asyncio.sleep(0.5)
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
