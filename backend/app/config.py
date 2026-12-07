import os
from dataclasses import dataclass, field
from typing import Optional

def _list(name, default):
    v = os.getenv(name)
    return [x.strip() for x in v.split(",") if x.strip()] if v else list(default)

@dataclass(frozen=True)
class Config:
    database_url: str = field(default_factory=lambda: os.getenv("SMARTSCAN_DB_URL", "sqlite:///./smartscan.db"))
    allowed_origins: list = field(default_factory=lambda: _list("SMARTSCAN_ALLOWED_ORIGINS", ["http://localhost:5173", "http://127.0.0.1:5173"]))
    allowed_hosts: list = field(default_factory=lambda: _list("SMARTSCAN_ALLOWED_HOSTS", ["localhost", "127.0.0.1"]))
    api_token: Optional[str] = field(default_factory=lambda: os.getenv("SMARTSCAN_API_TOKEN") or None)
    static_dir: Optional[str] = field(default_factory=lambda: os.getenv("SMARTSCAN_STATIC_DIR") or None)
    max_body_bytes: int = 1_000_000
    max_concurrent_scans: int = 2
    # Uploads: files dropped in the browser are copied to a workspace folder and scanned there; originals are never touched.
    upload_dir: Optional[str] = field(default_factory=lambda: os.getenv("SMARTSCAN_UPLOAD_DIR") or None)  # default: <data dir>/uploads
    max_upload_file_bytes: int = field(default_factory=lambda: int(os.getenv("SMARTSCAN_MAX_UPLOAD_MB", "200")) * 1024 * 1024)
    max_upload_files: int = 200
    max_upload_total_bytes: int = 2 * 1024 * 1024 * 1024
