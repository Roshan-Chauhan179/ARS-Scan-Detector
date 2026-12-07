"""Analytics computed from stored scan data only. Nothing here is estimated or hardcoded."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from app.api.deps import get_db
from app.models import DupGroupFile, File, Scan, ScanExtensionStat
from app.schemas import ScanOut

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _scan(db, scan_id):
    """The requested scan, or the latest completed one. None when there is no data."""
    if scan_id is None:
        return db.scalars(select(Scan).where(Scan.scan_status == "completed").order_by(Scan.id.desc()).limit(1)).first()
    s = db.get(Scan, scan_id)
    if not s:
        raise HTTPException(404, "Scan not found")
    return s


def _seconds(s: Scan):
    return round((s.completed_at - s.started_at).total_seconds(), 2) if s.completed_at and s.started_at else None


@router.get("/overview")
def overview(scan_id: int | None = None, db=Depends(get_db)):
    s = _scan(db, scan_id)
    completed = db.scalars(select(Scan).where(Scan.scan_status == "completed")).all()
    durations = [d for d in (_seconds(c) for c in completed) if d is not None]
    lifetime = {"scans": db.scalar(select(func.count(Scan.id))), "completed_scans": len(completed),
                "average_scan_seconds": round(sum(durations) / len(durations), 2) if durations else None,
                "total_files_scanned": sum(c.total_files for c in completed)}
    if s is None:
        return {"has_data": False, "scan": None, "totals": None, "lifetime": lifetime}
    extras = s.duplicate_files
    return {"has_data": True, "scan": ScanOut.model_validate(s), "lifetime": lifetime,
            "totals": {"files": s.total_files, "bytes": s.total_bytes, "duplicate_groups": s.duplicate_groups,
                       "duplicate_files": extras, "recoverable_bytes": s.recoverable_bytes,
                       "duplicate_file_percent": round(extras * 100 / s.total_files, 2) if s.total_files else 0.0,
                       "recoverable_percent": round(s.recoverable_bytes * 100 / s.total_bytes, 2) if s.total_bytes else 0.0,
                       "duration_seconds": _seconds(s)}}


@router.get("/file-types")
def file_types(scan_id: int | None = None, limit: int = Query(20, ge=1, le=100), db=Depends(get_db)):
    """Storage by extension over ALL scanned files, plus the removable duplicate copies per extension."""
    s = _scan(db, scan_id)
    if s is None:
        return {"has_data": False, "scan_id": None, "available": False, "items": []}
    stats = db.scalars(select(ScanExtensionStat).where(ScanExtensionStat.scan_id == s.id)).all()
    dup = {e: (int(c), int(b)) for e, c, b in db.execute(
        select(File.extension, func.count(File.id), func.coalesce(func.sum(File.file_size), 0))
        .join(DupGroupFile, DupGroupFile.file_id == File.id)
        .where(File.scan_id == s.id, DupGroupFile.suggested_keep.is_(False)).group_by(File.extension))}
    total_bytes = sum(x.total_bytes for x in stats)
    items = sorted(({"extension": x.extension or "(none)", "file_count": x.file_count, "bytes": x.total_bytes,
                     "percent_of_bytes": round(x.total_bytes * 100 / total_bytes, 2) if total_bytes else 0.0,
                     "duplicate_extra_files": dup.get(x.extension, (0, 0))[0],
                     "duplicate_recoverable_bytes": dup.get(x.extension, (0, 0))[1]} for x in stats),
                   key=lambda i: -i["bytes"])
    # `available` is false for scans made before extension statistics existed; the UI says so instead of showing zeros
    return {"has_data": True, "scan_id": s.id, "available": bool(stats), "total_bytes": total_bytes,
            "shown": min(limit, len(items)), "total_types": len(items), "items": items[:limit]}


@router.get("/history")
def history(limit: int = Query(30, ge=1, le=200), db=Depends(get_db)):
    """Completed scans, oldest first, for trend charts."""
    rows = db.scalars(select(Scan).where(Scan.scan_status == "completed").order_by(Scan.id.desc()).limit(limit)).all()
    out = []
    for s in reversed(rows):
        d = _seconds(s)
        out.append({"scan_id": s.id, "scan_name": s.scan_name, "completed_at": s.completed_at, "files": s.total_files,
                    "bytes": s.total_bytes, "duplicate_groups": s.duplicate_groups, "duplicate_files": s.duplicate_files,
                    "recoverable_bytes": s.recoverable_bytes, "duration_seconds": d,
                    "files_per_second": round(s.total_files / d, 1) if d else None})
    return {"items": out}
