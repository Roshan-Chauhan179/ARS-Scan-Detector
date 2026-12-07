"""Helpers for running ARS Scan Detector as a local desktop application (Windows first, works elsewhere)."""
import os, socket, sys, threading
from pathlib import Path
from typing import Optional


def data_dir() -> Path:
    """Per-user folder for the database and logs. %LOCALAPPDATA%\\SmartScanAI on Windows; ~/.smartscan-ai elsewhere."""
    override = os.getenv("SMARTSCAN_DATA_DIR")
    if override:
        base = Path(override)
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "SmartScanAI"
    else:
        base = Path.home() / ".smartscan-ai"
    base.mkdir(parents=True, exist_ok=True)
    return base


def list_drives() -> list[str]:
    """Windows: existing drive roots such as C:\\ and external drives. Other systems: ['/']."""
    if os.name != "nt":
        return ["/"]
    try:
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        letters = [chr(65 + i) for i in range(26) if mask & (1 << i)]
    except Exception:
        letters = [chr(c) for c in range(65, 91)]
    return [f"{l}:\\" for l in letters if os.path.exists(f"{l}:\\")]


def find_free_port(preferred: int = 8765, host: str = "127.0.0.1") -> int:
    """The preferred port if it is free, otherwise any free port assigned by the OS."""
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("no free local port available")


def resource_path(*parts: str) -> Path:
    """Locate bundled files both from source and from a PyInstaller build (sys._MEIPASS)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base.joinpath(*parts)


def picker_available() -> bool:
    if os.getenv("SMARTSCAN_ENABLE_PICKER") != "1":
        return False
    try:
        import tkinter  # noqa: F401
        return True
    except ImportError:
        return False


def pick_folder() -> Optional[str]:
    """Open the native folder dialog on this machine. Returns an absolute path or None if cancelled.
    Runs in its own thread so Tk never touches the server's event loop thread."""
    result: dict = {}

    def run():
        try:
            import tkinter
            from tkinter import filedialog
            root = tkinter.Tk(); root.withdraw(); root.attributes("-topmost", True)
            result["path"] = filedialog.askdirectory(mustexist=True, parent=root) or None
            root.destroy()
        except Exception as e:  # no display, Tk missing, etc.
            result["error"] = str(e)

    t = threading.Thread(target=run, daemon=True); t.start(); t.join()
    if "error" in result:
        raise RuntimeError("Folder dialog is not available on this system")
    p = result.get("path")
    return os.path.normpath(p) if p else None


def sibling_folders(path: str) -> dict:
    """Folders that sit next to `path` (inside its parent folder). Read-only: lists folder NAMES only and never reads
    file contents. Meant to be called only after the user explicitly asks to see the sibling folders; the user then
    chooses which ones to add, and every chosen folder is validated again when the scan starts.
    Raises PathRejected when the parent is a drive root, a protected system folder, or unreadable."""
    from app.utils.paths import PathRejected, check_scan_root
    folder = check_scan_root(path)
    parent = os.path.dirname(folder)
    try:
        check_scan_root(parent)  # same rules as any scan target: no drive roots, no system folders, must be readable
    except PathRejected as e:
        raise PathRejected(e.status, f"Sibling folders cannot be listed: {e.message}")
    items = []
    try:
        entries = sorted(os.scandir(parent), key=lambda e: e.name.lower())
    except OSError as e:
        raise PathRejected(403, f"Permission denied: cannot list {parent}: {e.strerror or e}")
    for e in entries:
        try:
            if not e.is_dir(follow_symlinks=False) or os.path.islink(e.path):
                continue
        except OSError:
            continue
        full = os.path.realpath(e.path)
        if os.path.normcase(full) == os.path.normcase(folder):
            continue
        try:
            check_scan_root(full)
            readable, reason = True, None
        except PathRejected as ex:
            readable, reason = False, ex.message
        items.append({"name": e.name, "path": full, "readable": readable, "reason": reason})
    return {"folder": folder, "parent": parent, "siblings": items}
