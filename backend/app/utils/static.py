"""Serve the built React app from the same origin as the API (used by the local desktop agent)."""
from pathlib import Path
from typing import Optional


def resolve_static(base: Path, request_path: str) -> Optional[Path]:
    """Map a URL path to a file inside `base`. Returns None if it escapes `base` or is not a file.
    Path traversal ('..', absolute paths, backslashes, NUL bytes) can never leave the directory."""
    if "\x00" in request_path or "\\" in request_path:
        return None
    base = base.resolve()
    candidate = (base / request_path.lstrip("/")).resolve()
    try:
        candidate.relative_to(base)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def mount_frontend(app, directory) -> None:
    """Add GET routes that serve files from `directory`, falling back to index.html for client-side (React Router) URLs.
    API paths are never shadowed: unknown /api/* paths return 404 JSON as before."""
    from fastapi import HTTPException
    from fastapi.responses import FileResponse
    base = Path(directory)
    index = base / "index.html"
    if not index.is_file():
        raise FileNotFoundError(f"Frontend build not found: {index}")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(404, "Not found")
        f = resolve_static(base, full_path)
        return FileResponse(f if f else index, headers={"Cache-Control": "no-cache"} if not f or f.name == "index.html" else None)
