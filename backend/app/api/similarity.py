import json, logging, time
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from app.api.deps import get_db
from app.core import similarity as engine
from app.models import (Scan, SimilarityGroup, SimilarityGroupFile, SimilarityPair, SimilarityRun, SimilaritySkipped, utcnow)
from app.schemas import (ComparisonOut, SimilarityCreate, SimilarityGroupList, SimilarityGroupOut, SimilarityPairOut,
                         SimilarityRunList, SimilarityRunOut, SkippedOut)

log = logging.getLogger("smartscan.similarity.api")
router = APIRouter(prefix="/api/similarity", tags=["similarity"])


def _run_out(request, run: SimilarityRun) -> SimilarityRunOut:
    out = SimilarityRunOut.model_validate(run)
    rt = request.app.state.sim_manager.get(run.id)
    if rt and not rt.done.is_set():
        out.progress = dict(rt.progress, elapsed_seconds=round(time.monotonic() - rt.started, 1))
    return out


def _get(db, run_id) -> SimilarityRun:
    run = db.get(SimilarityRun, run_id)
    if not run:
        raise HTTPException(404, "Similarity run not found")
    return run


@router.post("", response_model=SimilarityRunOut, status_code=202)
def start_run(body: SimilarityCreate, request: Request, db=Depends(get_db)):
    mgr = request.app.state.sim_manager
    scan = db.get(Scan, body.scan_id)
    if not scan:
        raise HTTPException(404, "Scan not found")
    if scan.scan_status != "completed":
        raise HTTPException(409, "Similarity analysis needs a completed scan")
    if mgr.running_count():
        raise HTTPException(409, "A similarity analysis is already running")
    opts = json.loads(scan.options_json or "{}")
    run = SimilarityRun(scan_id=scan.id, threshold=body.threshold, status="running", started_at=utcnow())
    db.add(run); db.commit(); db.refresh(run)
    mgr.start(run.id, scan.root_folders, opts.get("recursive", True), opts.get("excluded_dirs", []), body.threshold)
    log.info("similarity run %s started for scan %s", run.id, scan.id)
    return _run_out(request, run)


@router.get("", response_model=SimilarityRunList)
def list_runs(request: Request, scan_id: int | None = None, limit: int = Query(25, ge=1, le=200),
              offset: int = Query(0, ge=0), db=Depends(get_db)):
    q = select(SimilarityRun)
    if scan_id is not None:
        q = q.where(SimilarityRun.scan_id == scan_id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    items = db.scalars(q.order_by(SimilarityRun.id.desc()).limit(limit).offset(offset)).all()
    return SimilarityRunList(total=total, items=[_run_out(request, r) for r in items])


@router.get("/groups/{group_id}/compare", response_model=ComparisonOut)
def compare(group_id: int, file_a: int = Query(ge=1), file_b: int = Query(ge=1), db=Depends(get_db)):
    """Compare two documents of one group. File ids are resolved to paths server-side; no client paths are accepted."""
    if file_a == file_b:
        raise HTTPException(400, "Choose two different files")
    rows = db.scalars(select(SimilarityGroupFile).where(SimilarityGroupFile.group_id == group_id,
                                                         SimilarityGroupFile.id.in_([file_a, file_b]))).all()
    by_id = {r.id: r for r in rows}
    if len(by_id) != 2:
        raise HTTPException(404, "Files do not belong to this similarity group")
    a, b = by_id[file_a], by_id[file_b]
    try:
        c = engine.compare_documents(a.file_path, b.file_path)
    except engine.ExtractionError as e:
        raise HTTPException(409, f"Cannot compare: {e}")
    except engine.SimilarityUnavailable as e:
        raise HTTPException(503, str(e))
    return ComparisonOut(score=c.score, shared_terms=c.shared_terms, only_in_a=c.only_in_a, only_in_b=c.only_in_b,
                         excerpt_a=c.excerpt_a, excerpt_b=c.excerpt_b, file_a=a, file_b=b)


@router.get("/{run_id}", response_model=SimilarityRunOut)
def get_run(run_id: int, request: Request, db=Depends(get_db)):
    return _run_out(request, _get(db, run_id))


@router.post("/{run_id}/cancel", status_code=202)
def cancel_run(run_id: int, request: Request, db=Depends(get_db)):
    _get(db, run_id)
    if not request.app.state.sim_manager.cancel(run_id):
        raise HTTPException(409, "Run is not running")
    return {"run_id": run_id, "status": "cancelling"}


@router.get("/{run_id}/groups", response_model=SimilarityGroupList)
def list_groups(run_id: int, min_score: float = Query(0.0, ge=0.0, le=1.0), q: str | None = Query(None, max_length=200),
                limit: int = Query(25, ge=1, le=200), offset: int = Query(0, ge=0), db=Depends(get_db)):
    _get(db, run_id)
    query = select(SimilarityGroup).where(SimilarityGroup.run_id == run_id, SimilarityGroup.avg_score >= min_score)
    if q:  # filename / path search (substring, case-insensitive; LIKE wildcards are escaped)
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(SimilarityGroup.files.any(SimilarityGroupFile.file_path.ilike(like, escape="\\")))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(SimilarityGroup.avg_score.desc(), SimilarityGroup.id).limit(limit).offset(offset)).all()
    items = [SimilarityGroupOut(id=g.id, run_id=g.run_id, file_count=g.file_count, min_score=g.min_score, avg_score=g.avg_score,
                                files=g.files, pairs=[SimilarityPairOut(file_a_id=p.file_a_id, file_b_id=p.file_b_id, score=p.score)
                                                      for p in g.pairs]) for g in rows]
    return SimilarityGroupList(run_id=run_id, total=total, items=items)


@router.get("/{run_id}/skipped", response_model=list[SkippedOut])
def skipped(run_id: int, db=Depends(get_db)):
    _get(db, run_id)
    return db.scalars(select(SimilaritySkipped).where(SimilaritySkipped.run_id == run_id).order_by(SimilaritySkipped.id)).all()
