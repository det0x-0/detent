from fastapi import APIRouter

from ..database.database import now
from ..errors import AppError
from ..schemas.requests import PolicyIn, PolicyPatch
from ..schemas.responses import PolicyOut
from .deps import App, Services

router = APIRouter(prefix="/api/projects/{project_id}/policies", tags=["Policies"])


def _policy(app: Services, project_id: int, policy_id: int) -> dict:
    app.monitor.project(project_id)
    policy = app.db.one("SELECT * FROM policies WHERE id = ? AND project_id = ?", policy_id, project_id)
    if policy is None:
        raise AppError("This policy does not exist.", 404, "not_found")
    return policy


def _values(data: PolicyIn) -> dict:
    return {**data.model_dump(exclude={"patterns", "terms"}), "patterns_json": data.patterns, "terms_json": data.terms}


@router.get("", response_model=list[PolicyOut])
def list_policies(project_id: int, app: App):
    app.monitor.project(project_id)
    return app.db.all("SELECT * FROM policies WHERE project_id = ? ORDER BY id", project_id)


@router.post("", response_model=PolicyOut, status_code=201)
def add_policy(project_id: int, data: PolicyIn, app: App):
    app.monitor.project(project_id)
    return _policy(app, project_id, app.db.insert("policies", project_id=project_id, created_at=now(), **_values(data)))


@router.put("/{policy_id}", response_model=PolicyOut)
def change_policy(project_id: int, policy_id: int, data: PolicyIn, app: App):
    _policy(app, project_id, policy_id)
    app.db.update("policies", policy_id, **_values(data))
    return _policy(app, project_id, policy_id)


@router.patch("/{policy_id}", response_model=PolicyOut)
def switch_policy(project_id: int, policy_id: int, data: PolicyPatch, app: App):
    _policy(app, project_id, policy_id)
    app.db.update("policies", policy_id, enabled=data.enabled)
    return _policy(app, project_id, policy_id)


@router.delete("/{policy_id}", status_code=204)
def delete_policy(project_id: int, policy_id: int, app: App):
    """Audits keep their own copy of the policies, so the history does not change."""
    _policy(app, project_id, policy_id)
    app.db.run("DELETE FROM policies WHERE id = ?", policy_id)
