import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import ROOT, Settings
from backend.main import create_app

from . import fake_gateway

DEMO = ROOT / "scripts" / "demo_files"


def git(folder: Path, *args: str) -> str:
    command = ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false", *args]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def commit_all(folder: Path) -> None:
    if not (folder / ".git").exists():
        git(folder, "init", "-q", "-b", "main")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "state")


def wait_until(condition, seconds: float = 15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := condition():
            return result
        time.sleep(0.03)
    raise AssertionError("The expected state was not reached in time")


@pytest.fixture(scope="session")
def gateway():
    server = fake_gateway.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/v1"
    server.shutdown()


@pytest.fixture(autouse=True)
def reset_gateway():
    fake_gateway.Handler.bad_answers = fake_gateway.Handler.fail_status = 0
    fake_gateway.Handler.prompts = []


@pytest.fixture
def make_client(gateway, tmp_path):
    """Starts the real application with its own database. It can be started twice on the same data."""

    def make(**changes) -> TestClient:
        values = {
            "store_path": tmp_path / "store", "reports_path": tmp_path / "reports", "debounce_seconds": 0.15, "reconcile_seconds": 0.5,
            "omniroute_base_url": gateway, "omniroute_api_key": fake_gateway.KEY, "omniroute_model": fake_gateway.MODEL,
        }  # fmt: skip
        return TestClient(create_app(Settings(_env_file=None, **{**values, **changes})))

    return make


@pytest.fixture
def client(make_client):
    with make_client() as client:
        yield client


@pytest.fixture
def folder(tmp_path) -> Path:
    """A fresh copy of the practice project, with Git."""
    target = tmp_path / "shelfmate"
    shutil.copytree(DEMO / "baseline", target, ignore=shutil.ignore_patterns("__pycache__"))
    commit_all(target)
    return target


def play(folder: Path, scenario: str) -> None:
    for source in (DEMO / scenario).rglob("*.py"):
        (folder / source.relative_to(DEMO / scenario)).write_bytes(source.read_bytes())


class Driver:
    """Short ways to use the API in tests."""

    def __init__(self, client: TestClient, project_id: int):
        self.client, self.id = client, project_id

    def changes(self) -> dict:
        return self.client.get(f"/api/projects/{self.id}/changes").json()

    def paths(self) -> dict[str, str]:
        return {c["path"]: c["type"] for c in self.changes()["changes"]}

    def policy(self, **values) -> dict:
        response = self.client.post(f"/api/projects/{self.id}/policies", json=values)
        assert response.status_code == 201, response.text
        return response.json()

    def audit(self, summary: str = "") -> dict:
        started = self.client.post(f"/api/projects/{self.id}/audit", json={"agent_summary": summary})
        assert started.status_code == 202, started.text
        return self.finished(started.json()["id"])

    def finished(self, audit_id: int) -> dict:
        def ready():
            audit = self.client.get(f"/api/audits/{audit_id}").json()
            return audit if audit["state"] != "running" and audit["ai_status"] != "running" else None

        return wait_until(ready, 40)


@pytest.fixture
def driver(client, folder) -> Driver:
    response = client.post("/api/projects", json={
        "name": "Shelfmate", "path": str(folder), "test_command": "pytest -q",
        "task": "Improve the recommendation function. Do not remove, disable or modify existing user preference options.",
    })  # fmt: skip
    assert response.status_code == 201, response.text
    result = Driver(client, response.json()["id"])
    result.policy(text="Existing user preference settings must remain available.", kind="protected_files", patterns=["shelfmate/preferences.py"])
    assert client.post(f"/api/projects/{result.id}/monitor/start").status_code == 200
    return result


def check(audit: dict, key: str) -> dict:
    return next(c for c in audit["checks"] if c["key"] == key)
