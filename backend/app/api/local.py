import logging
from fastapi import APIRouter, HTTPException
from app.utils import local
from app.utils.paths import PathRejected

log = logging.getLogger("smartscan.local")
router = APIRouter(prefix="/api/local", tags=["local"])


@router.get("/info")
def info():
    """What the local agent can do on this machine. Contains no file contents and no personal data."""
    import os, platform
    return {"platform": "windows" if os.name == "nt" else platform.system().lower(), "drives": local.list_drives(),
            "folder_picker": local.picker_available()}


@router.post("/pick-folder")
def pick_folder():
    """Opens the native folder dialog on the machine running the backend (the user's own PC in local use).
    Choosing a folder here does not start a scan; the user still has to start it explicitly."""
    if not local.picker_available():
        raise HTTPException(501, "The native folder dialog is not enabled. Type the folder path instead.")
    try:
        path = local.pick_folder()
    except RuntimeError as e:
        raise HTTPException(501, str(e))
    return {"path": path}


@router.get("/siblings")
def siblings(path: str):
    """Lists the folders next to `path` so the user can choose to include them in a scan. Nothing is scanned here
    and the response holds names and paths only. The UI asks the user for permission before calling this."""
    try:
        return local.sibling_folders(path)
    except PathRejected as e:
        raise HTTPException(e.status, e.message)
