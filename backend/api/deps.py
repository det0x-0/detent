"""The services that the endpoints use. main.py creates them once."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from ..config import Settings
from ..database.database import Database
from ..services.ai_service import AIService
from ..services.audit_service import AuditService
from ..services.diff_service import DiffService
from ..services.monitoring_service import MonitoringService


@dataclass
class Services:
    settings: Settings
    db: Database
    monitor: MonitoringService
    diffs: DiffService
    ai: AIService
    audits: AuditService


def _services(request: Request) -> Services:
    return request.app.state.services


App = Annotated[Services, Depends(_services)]


def session_view(session: dict | None) -> dict | None:
    return {**session, "files": len(session["current"])} if session else None
