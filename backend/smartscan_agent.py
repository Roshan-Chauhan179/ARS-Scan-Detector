"""ARS Scan Detector local agent: starts the API and the web UI on this computer only (127.0.0.1) and opens the browser.

Nothing is sent to any server. Scanning happens in this process, on this machine.
Run from source:   python smartscan_agent.py
Packaged (Windows): ARSScanDetector.exe  (built by packaging/build_windows.ps1)
"""
import argparse, json, logging, os, sys, threading, time, urllib.request, webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

DEFAULT_PORT = 8765
HOST = "127.0.0.1"


def configure_environment(port: int, data: Path, frontend_dir, environ=None) -> dict:
    """Set the variables the backend reads. Returns the values set (for tests/logging)."""
    env = os.environ if environ is None else environ
    env.setdefault("SMARTSCAN_DB_URL", "sqlite:///" + (data / "smartscan.db").as_posix())
    origins = f"http://127.0.0.1:{port},http://localhost:{port}"
    env["SMARTSCAN_ALLOWED_ORIGINS"] = origins + (",http://localhost:5173,http://127.0.0.1:5173" if env.get("SMARTSCAN_DEV") else "")
    env["SMARTSCAN_ALLOWED_HOSTS"] = "localhost,127.0.0.1"
    env["SMARTSCAN_ENABLE_PICKER"] = "1"
    if frontend_dir and (Path(frontend_dir) / "index.html").is_file():
        env["SMARTSCAN_STATIC_DIR"] = str(frontend_dir)
    return {k: env.get(k) for k in ("SMARTSCAN_DB_URL", "SMARTSCAN_ALLOWED_ORIGINS", "SMARTSCAN_STATIC_DIR")}


def already_running(port: int, timeout: float = 1.5) -> bool:
    """True if an ARS Scan Detector API answers on this port (so a second copy should not start)."""
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/health", timeout=timeout) as r:
            return json.loads(r.read().decode()).get("status") == "ok"
    except Exception:
        return False


def wait_until_healthy(port: int, seconds: float = 30.0) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if already_running(port, 1.0):
            return True
        time.sleep(0.25)
    return False


def migrate(script_location: Path) -> None:
    """Bring the local database to the latest schema (creates it on first run)."""
    from alembic import command
    from alembic.config import Config
    cfg = Config()
    cfg.set_main_option("script_location", str(script_location))
    command.upgrade(cfg, "head")


def setup_logging(data: Path) -> None:
    (data / "logs").mkdir(exist_ok=True)
    handler = RotatingFileHandler(data / "logs" / "smartscan.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), handlers=[handler, logging.StreamHandler()],
                        format="%(asctime)s %(levelname)s %(name)s %(message)s", force=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ARS Scan Detector local agent")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-browser", action="store_true", help="do not open the web browser")
    ap.add_argument("--frontend-dir", help="folder with the built web app (default: bundled or ../frontend/dist)")
    a = ap.parse_args(argv)

    from app.utils.local import data_dir, find_free_port, resource_path
    if already_running(a.port):
        print(f"ARS Scan Detector is already running at http://{HOST}:{a.port}")
        if not a.no_browser:
            webbrowser.open(f"http://{HOST}:{a.port}")
        return 0
    port = find_free_port(a.port, HOST)
    data = data_dir()
    setup_logging(data)
    log = logging.getLogger("smartscan.agent")
    frontend = Path(a.frontend_dir) if a.frontend_dir else next(
        (p for p in (resource_path("frontend_dist"), resource_path("..", "frontend", "dist")) if (p / "index.html").is_file()), None)
    configure_environment(port, data, frontend)
    log.info("data folder: %s", data)  # path only; no file names or contents are logged
    if frontend is None:
        log.warning("Web app build not found. Only the API is available. Build it with: npm run build (in frontend/)")
    migrate(resource_path("migrations"))

    import uvicorn
    from app.main import app  # imported after the environment is configured
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=port, log_config=None))
    url = f"http://{HOST}:{port}"

    def open_when_ready():
        if wait_until_healthy(port) and not a.no_browser and frontend is not None:
            webbrowser.open(url)
    threading.Thread(target=open_when_ready, daemon=True).start()
    print(f"ARS Scan Detector is running at {url}\nPress Ctrl+C or close this window to stop. Data: {data}")
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
