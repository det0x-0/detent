from pathlib import Path

from fastapi import APIRouter

from ..database.database import now
from ..errors import AppError
from ..schemas.requests import ProjectIn, ProjectPatch
from ..schemas.responses import ProjectOut
from .deps import App, Services, session_view

router = APIRouter(prefix="/api/projects", tags=["Projects"])


def view(app: Services, project: dict) -> dict:
    session = app.monitor.session(project["id"])
    audits = app.audits.list(project["id"])
    git = "Not checked yet. Start monitoring first."
    if session:
        git = f"{session['git_branch']} at {session['git_commit'][:8]}" if session["git_commit"] else "No Git baseline. File snapshots are used."
    return {
        **project, "session": session_view(session), "git": git,
        "changed_files": len(app.diffs.net_changes(session)) if session else 0,
        "policies": app.db.value("SELECT COUNT(*) FROM policies WHERE project_id = ? AND enabled = 1", project["id"]),
        "last_audit": audits[0] if audits else None,
    }  # fmt: skip


def _folder(text: str) -> Path:
    # "Copy as path" in Windows Explorer puts quotation marks around the path.
    folder = Path(text.strip().strip("\"'")).expanduser()
    if not folder.is_absolute():
        raise AppError("Enter the full path of the folder, for example C:\\Projects\\my-app.", 422, "bad_path")
    if not folder.is_dir():
        raise AppError(f"The folder {folder} does not exist or cannot be opened.", 422, "bad_path")
    folder = folder.resolve()
    if folder == Path(folder.anchor) or folder == Path.home().resolve():
        raise AppError("Choose the folder of one project, not a whole drive or your user folder.", 422, "bad_path")
    return folder


@router.get("", response_model=list[ProjectOut])
def list_projects(app: App):
    return [view(app, p) for p in app.db.all("SELECT * FROM projects WHERE removed_at IS NULL ORDER BY id")]


@router.post("", response_model=ProjectOut, status_code=201)
def add_project(data: ProjectIn, app: App):
    folder = _folder(data.path)
    with app.db.transaction():
        if any(Path(p["path"]) == folder for p in app.db.all("SELECT path FROM projects WHERE removed_at IS NULL")):
            raise AppError("This folder is already registered.", 409, "duplicate")
        values = data.model_dump(exclude={"ignored", "path"})
        project_id = app.db.insert("projects", **values, path=str(folder), ignored_json=data.ignored, created_at=now())
    return view(app, app.monitor.project(project_id))


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, app: App):
    return view(app, app.monitor.project(project_id))


@router.patch("/{project_id}", response_model=ProjectOut)
def change_project(project_id: int, data: ProjectPatch, app: App):
    app.monitor.project(project_id)
    values = data.model_dump(exclude_none=True)
    if "ignored" in values:
        values["ignored_json"] = values.pop("ignored")
        app.monitor.ignored_changed(project_id, values["ignored_json"])
    if values:
        app.db.update("projects", project_id, **values)
    if "ignored_json" in values:
        app.monitor.restart_watcher(project_id)
    return view(app, app.monitor.project(project_id))


@router.delete("/{project_id}", status_code=204)
def remove_project(project_id: int, app: App):
    """Ends the monitoring. The folder is not touched, and earlier audits stay in the history."""
    app.monitor.stop(project_id)
    app.db.update("projects", project_id, removed_at=now())
