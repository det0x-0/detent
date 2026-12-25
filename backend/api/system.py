import shutil
from datetime import date, timedelta

from fastapi import APIRouter

from ..config import APP_VERSION
from ..schemas.responses import HealthOut, StatsOut
from ..services.risk_service import load_rules
from .deps import App

router = APIRouter(prefix="/api", tags=["System"])


@router.get("/health", response_model=HealthOut)
def health(app: App):
    demo = app.settings.demo_path
    return {
        "status": "ok", "version": APP_VERSION, "git": shutil.which("git") is not None, "demo_path": str(demo) if demo.is_dir() else None,
        "ai": app.ai.status(), "risk_rules": load_rules(app.settings.risk_rules_path).model_dump(),
    }  # fmt: skip


@router.get("/stats", response_model=StatsOut)
def stats(app: App):
    db = app.db
    projects = db.all("SELECT * FROM projects WHERE removed_at IS NULL")
    active = [p for p in projects if p["monitoring"]]
    audits = app.audits.list()
    done = [a for a in audits if a["state"] == "done" and a["changed_files"]]
    waiting = [a for a in done if a["review_status"] in ("pending", "investigating")]
    risk = dict.fromkeys(("critical", "high", "medium", "low", "clear"), 0)
    for audit in done:
        risk[audit["risk"]["level"]] += 1
    days = {r["day"]: r["number"] for r in db.all("SELECT date(detected_at, 'localtime') AS day, COUNT(*) AS number FROM changes GROUP BY day ORDER BY day DESC LIMIT 14")}
    today = date.today()
    activity = db.all(
        """SELECT * FROM (
             SELECT c.detected_at AS at, 'change' AS kind, p.name AS project, c.type || ' ' || c.path AS text, NULL AS audit_id, c.type AS detail
               FROM changes c JOIN projects p ON p.id = c.project_id
             UNION ALL
             SELECT COALESCE(a.finished_at, a.created_at), 'audit', p.name, 'Audit ' || a.id, a.id, a.state FROM audits a JOIN projects p ON p.id = a.project_id
             UNION ALL
             SELECT r.created_at, 'review', p.name, r.reviewer, r.audit_id, r.decision
               FROM reviews r JOIN audits a ON a.id = r.audit_id JOIN projects p ON p.id = a.project_id
           ) ORDER BY at DESC LIMIT 12"""
    )
    return {
        "projects": len(projects), "active_sessions": len(active),
        "files_monitored": sum(len((app.monitor.session(p["id"]) or {"current": {}})["current"]) for p in active),
        "total_changes": db.value("SELECT COUNT(*) FROM changes"), "failed_checks": sum(a["failed"] for a in waiting),
        "pending_reviews": len(waiting), "audits": len(done), "risk": risk,
        "changes_per_day": [{"day": d, "changes": days.get(d, 0)} for d in ((today - timedelta(days=i)).isoformat() for i in range(13, -1, -1))],
        "activity": activity,
    }  # fmt: skip
