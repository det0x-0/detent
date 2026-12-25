from fastapi import APIRouter

from ..errors import AppError
from ..schemas.responses import ChangesOut, DiffOut
from ..services.change_detection import Change, why_no_diff
from ..services.diff_service import FileDiff
from .deps import App, session_view

router = APIRouter(prefix="/api/projects/{project_id}", tags=["Changes"])


def _sha(entry: dict | None) -> str | None:
    return entry["sha"] if entry else None


@router.get("/changes", response_model=ChangesOut)
def changes(project_id: int, app: App):
    """changes: the difference between the baseline and now. history: every single event, newest first."""
    app.monitor.project(project_id)
    session = app.monitor.session(project_id)
    if session is None:
        return {"baseline": None, "changes": [], "history": []}
    history = app.db.all("SELECT * FROM changes WHERE project_id = ? ORDER BY id DESC LIMIT 500", project_id)
    last = app.db.one("SELECT id FROM audits WHERE project_id = ? AND session_id = ? AND state = 'done' ORDER BY id DESC LIMIT 1", project_id, session["id"])
    audited = {f["path"]: f for f in app.db.all("SELECT * FROM audit_files WHERE audit_id = ?", last["id"])} if last else {}
    seen: dict[str, str] = {}
    for event in history:
        if event["session_id"] == session["id"]:
            seen.setdefault(event["path"], event["detected_at"])
    result = []
    for change in app.diffs.net_changes(session):
        additions, deletions = app.diffs.counts(change)
        file = audited.get(change.path)
        checked = file is not None and _sha(file["before"]) == _sha(change.before) and _sha(file["after"]) == _sha(change.after)
        result.append({
            "path": change.path, "old_path": change.old_path, "type": change.type, "additions": additions, "deletions": deletions,
            "detected_at": seen.get(change.path), "status": file["status"] if checked else "not_verified", "audit_id": last["id"] if checked else None,
            "note": why_no_diff(change),
        })  # fmt: skip
    return {"baseline": session_view(session), "changes": result, "history": history}


@router.get("/diff", response_model=DiffOut)
def diff(project_id: int, app: App, path: str | None = None, change_id: int | None = None):
    """The diff of one file since the baseline (path), or of one event in the history (change_id)."""
    project = app.monitor.project(project_id)
    if change_id is not None:
        event = app.db.one("SELECT * FROM changes WHERE id = ? AND project_id = ?", change_id, project_id)
        if event is None:
            raise AppError("This change does not exist.", 404, "not_found")
        return _view(app.diffs.file_diff(Change(event["path"], event["type"], event["before"], event["after"], event["old_path"]), project, None))
    session = app.monitor.session(project_id)
    change = next((c for c in app.diffs.net_changes(session) if c.path == path), None) if session else None
    if change is None:
        raise AppError("This file does not differ from the baseline.", 404, "not_found")
    return _view(app.diffs.file_diff(change, project, session))


def _view(result: FileDiff) -> dict:
    return {
        "path": result.change.path, "old_path": result.change.old_path, "type": result.change.type, "diff": result.diff, "source": result.source,
        "note": result.note, "additions": result.additions, "deletions": result.deletions,
    }  # fmt: skip
