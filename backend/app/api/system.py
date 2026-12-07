import json
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, func, select
from app.api.deps import get_db
from datetime import timedelta
from app.models import AppSetting, CleanupItem, DeletionRecord, DupGroupFile, File, Scan, ScanExtensionStat, SimilarityRun, utcnow
from app.schemas import ScanOut, SettingsOut, SettingsUpdate

router = APIRouter(prefix="/api", tags=["system"])

@router.get("/health")
def health():
    return {"status": "ok"}

@router.get("/dashboard/stats")
def dashboard(db=Depends(get_db)):
    latest = db.scalars(select(Scan).where(Scan.scan_status == "completed").order_by(Scan.id.desc()).limit(1)).first()
    recent = db.scalars(select(Scan).order_by(Scan.id.desc()).limit(5)).all()
    dist = []
    if latest:
        dist = [{"extension": e or "(none)", "file_count": c, "bytes": int(b)} for e, c, b in db.execute(
            select(File.extension, func.count(File.id), func.sum(File.file_size))
            .join(DupGroupFile, DupGroupFile.file_id == File.id).where(File.scan_id == latest.id)
            .group_by(File.extension).order_by(func.count(File.id).desc()))]
    storage = []
    if latest:
        storage = [{"extension": e or "(none)", "file_count": c, "bytes": int(b)} for e, c, b in db.execute(
            select(ScanExtensionStat.extension, ScanExtensionStat.file_count, ScanExtensionStat.total_bytes)
            .where(ScanExtensionStat.scan_id == latest.id).order_by(ScanExtensionStat.total_bytes.desc()).limit(10))]
    since = utcnow() - timedelta(days=30)
    per_day = {}
    for sc in db.scalars(select(Scan).where(Scan.created_at >= since, Scan.scan_status == "completed")):
        d = per_day.setdefault(sc.created_at.date().isoformat(), {"date": sc.created_at.date().isoformat(), "scans": 0, "files_scanned": 0})
        d["scans"] += 1; d["files_scanned"] += sc.total_files
    recent_deletions = db.scalars(select(DeletionRecord).order_by(DeletionRecord.id.desc()).limit(5)).all()
    recent_similarity = db.scalars(select(SimilarityRun).order_by(SimilarityRun.id.desc()).limit(5)).all()
    moved = DeletionRecord.deletion_status == "moved_to_recycle_bin"
    cleanup = {"large": {"count": 0, "bytes": 0}, "junk": {"count": 0, "bytes": 0}, "empty_folder": {"count": 0, "bytes": 0}}
    if latest:
        for k, c, b in db.execute(select(CleanupItem.kind, func.count(CleanupItem.id), func.coalesce(func.sum(CleanupItem.size), 0))
                                  .where(CleanupItem.scan_id == latest.id).group_by(CleanupItem.kind)):
            cleanup[k] = {"count": int(c), "bytes": int(b)}
    return {
        "has_data": latest is not None,
        "cleanup": cleanup,                              # large files, junk files, empty folders (latest scan)
        "latest_scan": ScanOut.model_validate(latest) if latest else None,
        "recent_scans": [ScanOut.model_validate(s) for s in recent],
        "file_type_distribution": dist,                 # duplicate files by type (latest scan)
        "storage_by_type": storage,                     # ALL scanned files by type (latest scan; empty for older scans)
        "scan_activity": sorted(per_day.values(), key=lambda x: x["date"]),  # last 30 days, completed scans per day
        "recent_activity": {
            "deletions": [{"file_path": r.file_path, "status": r.deletion_status, "file_size": r.file_size, "at": r.created_at} for r in recent_deletions],
            "similarity_runs": [{"id": r.id, "scan_id": r.scan_id, "status": r.status, "group_count": r.group_count, "at": r.started_at} for r in recent_similarity],
        },
        "totals": {
            "scans": db.scalar(select(func.count(Scan.id))),
            "completed_scans": db.scalar(select(func.count(Scan.id)).where(Scan.scan_status == "completed")),
            "running_scans": db.scalar(select(func.count(Scan.id)).where(Scan.scan_status == "running")),
            "total_bytes_latest": latest.total_bytes if latest else 0,
            "files_moved_to_recycle_bin": db.scalar(select(func.count(DeletionRecord.id)).where(moved)),
            "bytes_moved_to_recycle_bin": int(db.scalar(select(func.coalesce(func.sum(DeletionRecord.file_size), 0)).where(moved))),
        },
    }

def _load_settings(db) -> SettingsOut:
    vals = {r.setting_key: json.loads(r.setting_value) for r in db.scalars(select(AppSetting))}
    return SettingsOut(**{k: v for k, v in vals.items() if k in SettingsOut.model_fields})

@router.get("/settings", response_model=SettingsOut)
def get_settings(db=Depends(get_db)):
    return _load_settings(db)

@router.put("/settings", response_model=SettingsOut)
def put_settings(body: SettingsUpdate, db=Depends(get_db)):
    """Partial update: omitted fields are unchanged."""
    for key, val in body.model_dump(exclude_none=True).items():
        row = db.scalars(select(AppSetting).where(AppSetting.setting_key == key)).first()
        if row:
            row.setting_value, row.updated_at = json.dumps(val), utcnow()
        else:
            db.add(AppSetting(setting_key=key, setting_value=json.dumps(val)))
    db.commit()
    return _load_settings(db)

@router.delete("/history")
def clear_history(request: Request, confirm: bool = False, db=Depends(get_db)):
    """Deletes scan metadata only. Never touches files on disk."""
    if not confirm:
        raise HTTPException(400, "Explicit confirmation required: pass confirm=true")
    if request.app.state.manager.running_count():
        raise HTTPException(409, "Cannot clear history while a scan is running")
    n = db.scalar(select(func.count(Scan.id)))
    db.execute(delete(Scan))  # child tables are removed by ON DELETE CASCADE
    db.commit()
    return {"deleted_scans": n}
