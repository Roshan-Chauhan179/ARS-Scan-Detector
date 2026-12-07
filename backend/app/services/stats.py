from sqlalchemy import delete, func, select, update
import os
from app.models import DupGroup, DupGroupFile, File, Scan

def recalc(db, scan: Scan):
    n, extras, rec = db.execute(select(
        func.count(DupGroup.id), func.coalesce(func.sum(DupGroup.duplicate_count - 1), 0),
        func.coalesce(func.sum(DupGroup.file_size * (DupGroup.duplicate_count - 1)), 0)
    ).where(DupGroup.scan_id == scan.id)).one()
    scan.duplicate_groups, scan.duplicate_files, scan.recoverable_bytes = int(n), int(extras), int(rec)

def reconcile_after_deletion(db, scan: Scan, file_ids):
    """Drop removed files from their groups; a group with fewer than two copies is no longer a duplicate."""
    affected = set(db.scalars(select(DupGroupFile.group_id).where(DupGroupFile.file_id.in_(file_ids))))
    db.execute(delete(DupGroupFile).where(DupGroupFile.file_id.in_(file_ids)))
    for gid in affected:
        n = db.scalar(select(func.count()).select_from(DupGroupFile).where(DupGroupFile.group_id == gid))
        if n <= 1:
            db.execute(delete(DupGroupFile).where(DupGroupFile.group_id == gid))
            db.execute(delete(DupGroup).where(DupGroup.id == gid))
        else:
            db.execute(update(DupGroup).where(DupGroup.id == gid).values(duplicate_count=n))
            if not db.scalar(select(func.count()).select_from(DupGroupFile).where(
                    DupGroupFile.group_id == gid, DupGroupFile.suggested_keep.is_(True))):
                first = db.scalar(select(func.min(DupGroupFile.id)).where(DupGroupFile.group_id == gid))
                db.execute(update(DupGroupFile).where(DupGroupFile.id == first).values(suggested_keep=True))
    recalc(db, scan)


def _root_key(scan: Scan):
    return sorted(os.path.normcase(r) for r in scan.root_folders)

def prune_superseded(db, scan: Scan) -> int:
    """Repeated scans of the same folders/files must not pile up identical rows. When `scan` completes, the per-file
    and per-group rows of OLDER completed scans over exactly the same targets are removed (they are superseded by
    this scan's fresh result). The scan rows themselves stay, so history keeps its counts, dates and deletion records.
    Returns the number of older scans whose detail rows were removed."""
    key, pruned = _root_key(scan), 0
    for old in db.scalars(select(Scan).where(Scan.id != scan.id, Scan.scan_status == "completed", Scan.id < scan.id)):
        if _root_key(old) != key:
            continue
        gids = select(DupGroup.id).where(DupGroup.scan_id == old.id)
        db.execute(delete(DupGroupFile).where(DupGroupFile.group_id.in_(gids)))
        db.execute(delete(DupGroup).where(DupGroup.scan_id == old.id))
        db.execute(delete(File).where(File.scan_id == old.id))
        pruned += 1
    return pruned
