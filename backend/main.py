"""Builds the application: settings, storage, services, endpoints and the web interface."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api import audits, changes, monitoring, policies, projects, reviews, system
from .api.deps import Services
from .config import APP_VERSION, ROOT, Settings, get_settings
from .database.database import Database
from .errors import AppError
from .services.ai_service import AIService
from .services.audit_service import AuditService
from .services.diff_service import DiffService
from .services.git_service import GitService
from .services.monitoring_service import MonitoringService
from .services.risk_service import load_rules
from .services.snapshot_service import SnapshotService

DIST = ROOT / "frontend" / "dist"
LOCAL = ["localhost", "127.0.0.1", "testserver"]


def _error(message: str, status: int, code: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status)


def create_app(settings: Settings | None = None, dist: Path = DIST) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
        load_rules(settings.risk_rules_path)  # A mistake in the rules should show now, not in the middle of an audit.
        db = Database(settings.store_path / "detent.db")
        git, snapshots, ai = GitService(), SnapshotService(settings.store_path, settings.max_content_bytes, settings.max_files), AIService(settings)
        monitor, diffs = MonitoringService(db, settings, snapshots, git), DiffService(snapshots, git)
        audit = AuditService(db, settings, monitor, diffs, git, ai)
        app.state.services = Services(settings, db, monitor, diffs, ai, audit)
        monitor.resume_all()
        yield
        monitor.close()
        audit.close()
        db.close()

    app = FastAPI(title="Detent", version=APP_VERSION, lifespan=lifespan, description="Checks what an AI coding agent really changed.")
    # Detent can read folders and run test commands, so only this computer may use it.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL)

    @app.middleware("http")
    async def same_computer(request: Request, call_next):
        """Another website that is open in the browser must not be able to send commands to Detent."""
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin and urlsplit(origin).hostname not in LOCAL:
            return _error("Requests from other websites are refused.", 403, "foreign_origin")
        return await call_next(request)

    @app.exception_handler(AppError)
    async def app_error(_: Request, error: AppError):
        return _error(error.message, error.status, error.code)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError):
        first = error.errors()[0]
        field = ".".join(str(p) for p in first["loc"][1:])
        message = str(first["msg"]).removeprefix("Value error, ")
        return _error(message if first["type"] == "value_error" or not field else f"{field}: {message}", 422, "invalid_request")

    for module in (system, projects, monitoring, changes, policies, audits, reviews):
        app.include_router(module.router)

    @app.get("/{path:path}", include_in_schema=False)
    def interface(path: str):
        """Serves the built interface. Unknown addresses open the app, which has its own pages."""
        if path.startswith("api/"):
            return _error("Unknown address.", 404, "not_found")
        file = (dist / path).resolve()
        if path and file.is_relative_to(dist.resolve()) and file.is_file():
            return FileResponse(file)
        if (dist / "index.html").is_file():
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})
        return _error("Build the interface first: npm run build in the frontend folder.", 503, "not_built")

    return app


app = create_app()
