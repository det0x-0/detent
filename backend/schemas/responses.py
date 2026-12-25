"""What the API sends back. FastAPI checks every answer against these models."""

from pydantic import BaseModel


class SessionOut(BaseModel):
    id: int
    started_at: str
    stopped_at: str | None
    origin: str
    git_commit: str | None
    git_branch: str | None
    files: int
    unreadable: list[str]


class ProjectOut(BaseModel):
    id: int
    name: str
    path: str
    description: str
    task: str
    test_command: str
    test_timeout: int
    ignored: list[str]
    monitoring: bool
    problem: str
    created_at: str
    last_scan_at: str | None
    session: SessionOut | None
    git: str
    changed_files: int
    policies: int
    last_audit: dict | None


class ChangeOut(BaseModel):
    id: int | None = None
    path: str
    old_path: str | None
    type: str
    additions: int | None
    deletions: int | None
    detected_at: str | None
    status: str = "not_verified"
    audit_id: int | None = None
    note: str = ""


class ChangesOut(BaseModel):
    baseline: SessionOut | None
    changes: list[ChangeOut]
    history: list[ChangeOut]


class DiffOut(BaseModel):
    path: str
    old_path: str | None
    type: str
    diff: str
    source: str
    note: str
    additions: int | None
    deletions: int | None


class PolicyOut(BaseModel):
    id: int
    project_id: int
    text: str
    kind: str
    patterns: list[str]
    terms: list[str]
    severity: str
    enabled: bool
    created_at: str


class TestRunOut(BaseModel):
    __test__ = False
    id: int
    created_at: str
    command: str
    status: str
    exit_code: int | None
    seconds: float
    stdout: str
    stderr: str
    message: str


class AuditStarted(BaseModel):
    id: int
    state: str


class AuditRow(BaseModel):
    id: int
    project_id: int
    project_name: str
    created_at: str
    finished_at: str | None
    state: str
    stage: str
    error: str
    review_status: str
    ai_status: str
    risk: dict | None
    changed_files: int
    failed: int
    warnings: int
    passed: int
    ai_findings: int
    tests: str | None


class FindingOut(BaseModel):
    id: int
    audit_id: int
    source: str
    rule: str
    title: str
    severity: str
    files: list[str]
    lines: list[dict]
    explanation: str
    evidence: list[dict]
    policy: str | None
    action: str
    confidence: str | None
    accepted: bool


class AuditOut(BaseModel):
    id: int
    project_id: int
    session_id: int
    project: dict
    created_at: str
    finished_at: str | None
    state: str
    stage: str
    error: str
    task: str
    agent_summary: str
    policies: list[dict]
    baseline_label: str
    review_status: str
    ai_status: str
    ai_message: str
    ai: dict | None
    risk: dict | None
    stale: bool
    is_latest_baseline: bool
    files_monitored: int
    files: list[dict]
    checks: list[dict]
    findings: list[FindingOut]
    tests: TestRunOut | None
    reviews: list[dict]


class StatsOut(BaseModel):
    projects: int
    active_sessions: int
    files_monitored: int
    total_changes: int
    failed_checks: int
    pending_reviews: int
    audits: int
    risk: dict[str, int]
    changes_per_day: list[dict]
    activity: list[dict]


class HealthOut(BaseModel):
    status: str
    version: str
    git: bool
    demo_path: str | None
    ai: dict
    risk_rules: dict
