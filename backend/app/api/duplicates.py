import os
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from app.api.deps import get_db
from app.models import DupGroup, DupGroupFile, File, Scan
from app.schemas import GroupFileOut, GroupList, GroupOut

router = APIRouter(prefix="/api/duplicates", tags=["duplicates"])

def _group_out(g: DupGroup, check_disk=False) -> GroupOut:
    files = [GroupFileOut(file_id=m.file.id, filename=m.file.filename, file_path=m.file.file_path,
                          extension=m.file.extension, file_size=m.file.file_size, sha256_hash=m.file.sha256_hash,
                          modified_at=m.file.modified_at, suggested_keep=m.suggested_keep,
                          exists_on_disk=os.path.isfile(m.file.file_path) if check_disk else None) for m in g.members]
    return GroupOut(id=g.id, scan_id=g.scan_id, sha256_hash=g.sha256_hash, file_size=g.file_size,
                    duplicate_count=g.duplicate_count, recoverable_bytes=g.file_size * (g.duplicate_count - 1), files=files)

@router.get("", response_model=GroupList)
def list_groups(scan_id: int | None = None, extension: str | None = None, limit: int = Query(25, ge=1, le=200),
                offset: int = Query(0, ge=0), db=Depends(get_db)):
    if scan_id is None:  # default: most recent completed scan
        scan_id = db.scalar(select(Scan.id).where(Scan.scan_status == "completed").order_by(Scan.id.desc()).limit(1))
    if scan_id is None:
        return GroupList(scan_id=None, total=0, items=[])
    if not db.get(Scan, scan_id):
        raise HTTPException(404, "Scan not found")
    q = select(DupGroup).where(DupGroup.scan_id == scan_id)
    if extension:
        ext = "." + extension.lower().lstrip(".")
        q = q.where(DupGroup.members.any(DupGroupFile.file.has(File.extension == ext)))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.options(selectinload(DupGroup.members)).order_by(
        (DupGroup.file_size * (DupGroup.duplicate_count - 1)).desc(), DupGroup.id).limit(limit).offset(offset)).all()
    return GroupList(scan_id=scan_id, total=total, items=[_group_out(g) for g in rows])

@router.get("/{group_id}", response_model=GroupOut)
def get_group(group_id: int, db=Depends(get_db)):
    g = db.get(DupGroup, group_id)
    if not g:
        raise HTTPException(404, "Duplicate group not found")
    return _group_out(g, check_disk=True)
