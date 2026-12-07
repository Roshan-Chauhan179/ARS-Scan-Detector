import hmac, logging, os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.api import analytics, cleanup, deletion, duplicates, library, local, scans, similarity, system, uploads
from app.config import Config
from app.database import Base, make_engine, make_session_factory
from app.services.scan_manager import ScanManager
from app.services.similarity_manager import SimilarityManager
from app.utils.body_limit import BodyLimit

log = logging.getLogger("smartscan")

def _err(status, message, **extra):
    return JSONResponse({"error": {"code": status, "message": message, **extra}}, status_code=status)

# Sent on every response. The UI is served from 127.0.0.1, and its confirm-deletion buttons must never be framed by another page
# (clickjacking); Origin/Host checks do not stop framing. frame-ancestors is the only CSP directive set, so scripts/styles are unaffected.
_SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                     "Content-Security-Policy": "frame-ancestors 'none'", "Referrer-Policy": "no-referrer"}

def _secure(response, path: str):
    for k, v in _SECURITY_HEADERS.items():
        response.headers[k] = v
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")  # API data (file paths) must not be kept by browser/proxy caches
    return response

def create_app(config: Config | None = None, trash=None, auto_create=False) -> FastAPI:
    cfg = config or Config()
    engine = make_engine(cfg.database_url)
    if auto_create:  # tests only; production schema comes from `alembic upgrade head`
        Base.metadata.create_all(engine)
        from app.core import library as _lib
        _c = engine.raw_connection()
        try: _lib.ensure_schema(_c)
        finally: _c.close()
    sf = make_session_factory(engine)
    manager = ScanManager(sf, cfg.max_concurrent_scans)
    sim_manager = SimilarityManager(sf)

    @asynccontextmanager
    async def lifespan(app):
        try:
            manager.recover_interrupted()
            sim_manager.recover_interrupted()
        except SQLAlchemyError:
            log.warning("Database not ready. Run: alembic upgrade head")
        yield
        manager.shutdown()
        sim_manager.shutdown()

    app = FastAPI(title="ARS Scan Detector API", version="0.1.0", lifespan=lifespan)
    app.state.session_factory, app.state.manager, app.state.trash, app.state.config = sf, manager, trash, cfg
    app.state.sim_manager = sim_manager
    app.state.engine = engine

    @app.middleware("http")
    async def guard(request: Request, call_next):
        origin = request.headers.get("origin")
        path = request.url.path
        if origin and origin not in cfg.allowed_origins:
            return _secure(_err(403, "Origin not allowed"), path)
        if cfg.api_token and request.method != "OPTIONS" and request.url.path != "/api/health":
            if not hmac.compare_digest(request.headers.get("x-smartscan-token", ""), cfg.api_token):
                return _secure(_err(401, "Missing or invalid API token"), path)
        return _secure(await call_next(request), path)

    app.add_middleware(CORSMiddleware, allow_origins=cfg.allowed_origins, allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["Content-Type", "X-SmartScan-Token"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=cfg.allowed_hosts)  # blocks DNS-rebinding

    app.add_middleware(BodyLimit, max_bytes=cfg.max_body_bytes, path_limits={"/api/uploads": cfg.max_upload_file_bytes + 1024 * 1024})  # added last: outermost

    @app.exception_handler(StarletteHTTPException)
    async def http_err(_r, e): return _err(e.status_code, str(e.detail))

    @app.exception_handler(RequestValidationError)
    async def val_err(_r, e):  # report field and rule only; never echo submitted values
        return _err(422, "Validation failed", details=[{"field": ".".join(map(str, x["loc"])), "message": x["msg"]} for x in e.errors()])

    @app.exception_handler(SQLAlchemyError)
    async def db_err(_r, e):
        log.exception("database error")
        if "no such table" in str(e).lower() or "no such column" in str(e).lower():  # schema never created, or behind the code
            return _err(500, "The database has not been set up or is out of date. In the backend folder run: python -m alembic upgrade head, then restart the backend.")
        return _err(500, "Database error")

    @app.exception_handler(Exception)
    async def any_err(_r, e):
        log.exception("unhandled error"); return _err(500, "Internal server error")

    for r in (system.router, scans.router, duplicates.router, deletion.router, similarity.router, analytics.router, cleanup.router, uploads.router, library.router, local.router):
        app.include_router(r)
    if cfg.static_dir:  # packaged/local mode: serve the built React app from the same origin (registered last)
        from app.utils.static import mount_frontend
        mount_frontend(app, cfg.static_dir)
    return app

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = create_app()
