from fastapi import APIRouter

from ..schemas.requests import ReviewIn
from ..schemas.responses import AuditOut
from .deps import App

router = APIRouter(prefix="/api/audits/{audit_id}", tags=["Reviews"])


@router.post("/review", response_model=AuditOut)
def review(audit_id: int, data: ReviewIn, app: App):
    """Records a human decision. Nothing in the monitored project changes."""
    app.audits.decide(audit_id, data.decision, data.comment, data.reviewer, data.finding_ids, data.new_baseline)
    return app.audits.full(audit_id)
