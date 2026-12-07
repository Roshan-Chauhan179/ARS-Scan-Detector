"""Stage files chosen in the browser so the normal scan can process them.

Browsers never reveal a file's real path, so dropped files are copied into an app-owned workspace folder (one folder
per batch) and that folder is then scanned with the existing POST /api/scans. Duplicate and similarity detection are
therefore the same code as for folder scans. The uploaded files are COPIES: the originals on the user's disk are never
read again or changed. Nothing is executed; policy is in app/utils/uploads.py."""
import logging, os, uuid
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query, Request
from app.utils import local, uploads as pol

log = logging.getLogger("smartscan.uploads")
router = APIRouter(prefix="/api/uploads", tags=["uploads"])
CHUNK_NOTE = "Upload failed"

def _root(request: Request) -> Path:
    cfg = request.app.state.config
    root = Path(cfg.upload_dir) if cfg.upload_dir else local.data_dir() / "uploads"
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()

def _batch_dir(request: Request, batch_id: str) -> Path:
    if not pol.BATCH_ID.match(batch_id or ""):
        raise HTTPException(400, "Invalid upload batch id")
    root = _root(request)
    d = (root / batch_id).resolve()
    if d.parent != root:  # defence in depth; the id pattern already excludes separators
        raise HTTPException(400, "Invalid upload batch id")
    if not d.is_dir():
        raise HTTPException(404, "Upload batch not found")
    return d

@router.get("/limits")
def limits(request: Request):
    cfg = request.app.state.config
    return {"max_file_bytes": cfg.max_upload_file_bytes, "max_files": cfg.max_upload_files,
            "max_total_bytes": cfg.max_upload_total_bytes, "blocked_extensions": list(pol.BLOCKED_EXTENSIONS)}

@router.post("/batches", status_code=201)
def create_batch(request: Request):
    bid = uuid.uuid4().hex
    d = _root(request) / bid
    d.mkdir()
    log.info("upload batch %s created", bid)
    return {"batch_id": bid, "folder": str(d)}

@router.put("/batches/{batch_id}/files")
async def upload_file(batch_id: str, request: Request, name: str = Query(..., min_length=1, max_length=1024)):
    """Raw request body = the file's bytes (no multipart). The size limit is enforced on the bytes actually received."""
    cfg = request.app.state.config
    d = _batch_dir(request, batch_id)
    try:
        clean = pol.clean_name(name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    why = pol.blocked_reason(clean)
    if why:
        raise HTTPException(415, why)
    existing = [p for p in d.iterdir() if p.is_file() and not p.name.startswith(pol.PART_PREFIX)]
    if len(existing) >= cfg.max_upload_files:
        raise HTTPException(409, f"At most {cfg.max_upload_files} files can be uploaded per scan")
    used = sum(p.stat().st_size for p in existing)
    final = pol.free_name(str(d), clean)
    part = pol.new_part_name()
    tmp = d / part
    size = 0
    try:
        with open(tmp, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > cfg.max_upload_file_bytes:
                    raise HTTPException(413, f"File is larger than the {cfg.max_upload_file_bytes // pol.MB} MB limit")
                if used + size > cfg.max_upload_total_bytes:
                    raise HTTPException(413, "The total size of this upload is too large")
                f.write(chunk)
        if size == 0:
            raise HTTPException(400, "The file is empty")
        os.replace(tmp, d / final)
    except OSError as e:
        log.warning("upload write failed: %s", e.strerror or type(e).__name__)  # no path in the log line
        raise HTTPException(507, "The file could not be saved on this computer (disk full or folder not writable)")
    finally:
        pol.discard_partial(str(d), part)  # no-op after os.replace; removes only our own partial file after a failure
    return {"name": final, "size": size}
