from pathlib import Path

from fastapi import APIRouter

from ..errors import AppError
from ..schemas.requests import StartIn
from ..schemas.responses import ProjectOut, SessionOut, TestRunOut
from ..services import test_runner
from .deps import App, session_view
from .projects import view

router = APIRouter(prefix="/api/projects/{project_id}", tags=["Monitoring"])


@router.post("/monitor/start", response_model=ProjectOut)
def start(project_id: int, app: App, data: StartIn | None = None):
    """Starts watching. The first start records the baseline. Later starts keep it, unless new_baseline is true."""
    app.monitor.start(project_id, data.new_baseline if data else False)
    return view(app, app.monitor.project(project_id))


@router.post("/monitor/stop", response_model=ProjectOut)
def stop(project_id: int, app: App):
    app.monitor.stop(project_id)
    return view(app, app.monitor.project(project_id))


@router.get("/sessions", response_model=list[SessionOut])
def sessions(project_id: int, app: App):
    app.monitor.project(project_id)
    return [session_view(s) for s in app.db.all("SELECT * FROM sessions WHERE project_id = ? ORDER BY id DESC", project_id)]


@router.post("/tests/run", response_model=TestRunOut)
def run_tests(project_id: int, app: App):
    """Runs the saved test command. The command cannot be passed in this request."""
    project = app.monitor.project(project_id)
    if not project["test_command"]:
        raise AppError("Save a test command for this project first.", 409, "no_command")
    result = test_runner.run_tests(project["test_command"], Path(project["path"]), project["test_timeout"])
    return app.db.one("SELECT * FROM test_runs WHERE id = ?", app.audits.save_test_run(project_id, result))


@router.get("/tests", response_model=list[TestRunOut])
def test_history(project_id: int, app: App):
    return app.db.all("SELECT * FROM test_runs WHERE project_id = ? ORDER BY id DESC LIMIT 20", project_id)


