"""The tables. Columns that end in _json hold JSON text."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    path TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    task TEXT NOT NULL DEFAULT '',
    test_command TEXT NOT NULL DEFAULT '',
    test_timeout INTEGER NOT NULL DEFAULT 120,
    ignored_json TEXT NOT NULL DEFAULT '[]',
    monitoring INTEGER NOT NULL DEFAULT 0,
    problem TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    last_scan_at TEXT,
    removed_at TEXT
);
-- One monitoring session has one baseline. "current" is the last state that Detent saw.
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    started_at TEXT NOT NULL,
    stopped_at TEXT,
    origin TEXT NOT NULL,
    git_commit TEXT,
    git_branch TEXT,
    git_dirty_json TEXT NOT NULL DEFAULT '[]',
    baseline_json TEXT NOT NULL,
    current_json TEXT NOT NULL,
    unreadable_json TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS policies (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    text TEXT NOT NULL,
    kind TEXT NOT NULL,
    patterns_json TEXT NOT NULL DEFAULT '[]',
    terms_json TEXT NOT NULL DEFAULT '[]',
    severity TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
-- The history of single file events, in the order in which they were seen.
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    path TEXT NOT NULL,
    old_path TEXT,
    type TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT,
    additions INTEGER,
    deletions INTEGER,
    detected_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audits (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    created_at TEXT NOT NULL,
    finished_at TEXT,
    state TEXT NOT NULL,
    stage TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    task TEXT NOT NULL,
    agent_summary TEXT NOT NULL DEFAULT '',
    policies_json TEXT NOT NULL,
    baseline_label TEXT NOT NULL DEFAULT '',
    manifest_json TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'pending',
    ai_status TEXT NOT NULL DEFAULT 'waiting',
    ai_message TEXT NOT NULL DEFAULT '',
    ai_json TEXT,
    risk_json TEXT
);
CREATE TABLE IF NOT EXISTS audit_files (
    id INTEGER PRIMARY KEY,
    audit_id INTEGER NOT NULL REFERENCES audits(id),
    path TEXT NOT NULL,
    old_path TEXT,
    type TEXT NOT NULL,
    additions INTEGER,
    deletions INTEGER,
    before_json TEXT,
    after_json TEXT,
    diff TEXT NOT NULL,
    diff_source TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'PASS'
);
CREATE TABLE IF NOT EXISTS checks (
    id INTEGER PRIMARY KEY,
    audit_id INTEGER NOT NULL REFERENCES audits(id),
    key TEXT NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    severity TEXT,
    policy TEXT,
    explanation TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    files_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY,
    audit_id INTEGER NOT NULL REFERENCES audits(id),
    source TEXT NOT NULL,
    rule TEXT NOT NULL,
    title TEXT NOT NULL,
    severity TEXT NOT NULL,
    files_json TEXT NOT NULL,
    lines_json TEXT NOT NULL,
    explanation TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    policy TEXT,
    action TEXT NOT NULL,
    confidence TEXT,
    accepted INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS test_runs (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    audit_id INTEGER REFERENCES audits(id),
    created_at TEXT NOT NULL,
    command TEXT NOT NULL,
    status TEXT NOT NULL,
    exit_code INTEGER,
    seconds REAL NOT NULL,
    stdout TEXT NOT NULL,
    stderr TEXT NOT NULL,
    message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY,
    audit_id INTEGER NOT NULL REFERENCES audits(id),
    created_at TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    decision TEXT NOT NULL,
    comment TEXT NOT NULL,
    findings_json TEXT NOT NULL,
    previous_status TEXT NOT NULL,
    new_status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS changes_project ON changes(project_id, id);
CREATE INDEX IF NOT EXISTS audits_project ON audits(project_id, id);
CREATE INDEX IF NOT EXISTS files_audit ON audit_files(audit_id);
CREATE INDEX IF NOT EXISTS checks_audit ON checks(audit_id);
CREATE INDEX IF NOT EXISTS findings_audit ON findings(audit_id);
"""
