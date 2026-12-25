from typing import Literal

from fastapi import APIRouter
from fastapi.responses import FileResponse

from ..errors import AppError
from ..schemas.requests import AuditIn
from ..schemas.responses import AuditOut, AuditRow, AuditStarted, FindingOut
from ..services import report_service
from .deps import App

router = APIRouter(prefix="/api", tags=["Audits"])


@router.post("/projects/{project_id}/audit", response_model=AuditStarted, status_code=202)
def start_audit(project_id: int, app: App, data: AuditIn | None = None):
    """Starts an audit in the background. Ask GET /api/audits/{id} until its state is no longer "running"."""
    return {"id": app.audits.start(project_id, data.agent_summary if data else ""), "state": "running"}


@router.get("/audits", response_model=list[AuditRow])
def list_audits(app: App, project_id: int | None = None):
    return app.audits.list(project_id)


@router.get("/audits/{audit_id}", response_model=AuditOut)
def get_audit(audit_id: int, app: App):
    return app.audits.full(audit_id)


@router.get("/audits/{audit_id}/findings", response_model=list[FindingOut])
def get_findings(audit_id: int, app: App, source: Literal["deterministic", "ai"] | None = None):
    return [f for f in app.audits.findings(audit_id) if source in (None, f["source"])]


@router.post("/audits/{audit_id}/ai", response_model=AuditStarted, status_code=202)
def retry_ai(audit_id: int, app: App):
    """Repeats the AI analysis of an audit whose analysis was unavailable."""
    app.audits.retry_ai(audit_id)
    return {"id": audit_id, "state": "running"}


@router.get("/audits/{audit_id}/report.{kind}")
def report(audit_id: int, kind: Literal["json", "html"], app: App):
    audit = app.audits.full(audit_id)
    if audit["state"] == "running":
        raise AppError("Wait until this audit has finished.", 409, "audit_running")
    file = report_service.save(app.settings.reports_path, audit, kind)
    return FileResponse(file, filename=file.name, media_type="application/json" if kind == "json" else "text/html")
