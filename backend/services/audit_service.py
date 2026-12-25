"""Runs an audit from start to end: changes, tests, checks, AI analysis, score. Then it records human decisions."""

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..config import Settings
from ..database.database import Database, now
from ..errors import AppError
from . import ai_auditor, test_runner
from .ai_service import AIService
from .change_detection import compare
from .diff_service import DiffService, FileDiff
from .git_service import GitError, GitService
from .monitoring_service import MonitoringService
from .risk_service import RiskRules, assess, load_rules
from .snapshot_service import Manifest, Scan
from .verification_engine import FAIL, WARNING, Facts, as_finding, file_status, run_checks

log = logging.getLogger("detent.audit")
DECISIONS = {"approve": "approved", "reject": "rejected", "investigate": "investigating"}


class AuditService:
    def __init__(self, db: Database, settings: Settings, monitor: MonitoringService, diffs: DiffService, git: GitService, ai: AIService):
        self.db, self.settings, self.monitor, self.diffs, self.git, self.ai = db, settings, monitor, diffs, git, ai
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="detent-audit")
        db.run("UPDATE audits SET state = 'failed', error = 'The backend was stopped during this audit. Start a new one.' WHERE state = 'running'")
        db.run("UPDATE audits SET ai_status = 'unavailable', ai_message = 'The backend was stopped during the analysis.' WHERE ai_status = 'running'")

    def close(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)

    def audit(self, audit_id: int) -> dict:
        audit = self.db.one("SELECT * FROM audits WHERE id = ?", audit_id)
        if audit is None:
            raise AppError("This audit does not exist.", 404, "not_found")
        return audit

    # --- Running ---

    def start(self, project_id: int, agent_summary: str) -> int:
        with self.monitor.lock(project_id):
            project = self.monitor.project(project_id)
            if self.db.one("SELECT id FROM audits WHERE project_id = ? AND state = 'running'", project_id):
                raise AppError("An audit of this project is already running.", 409, "audit_running")
            # Every file is read again here, so the audit does not depend on file events or time stamps.
            scan = self.monitor.refresh(project_id, None)
            session = self.monitor.session(project_id)
            policies = self.db.all("SELECT id, text, kind, patterns_json, terms_json, severity FROM policies WHERE project_id = ? AND enabled = 1 ORDER BY id", project_id)
            commit = f", commit {session['git_commit'][:8]}" if session["git_commit"] else ""
            audit_id = self.db.insert(
                "audits", project_id=project_id, session_id=session["id"], created_at=now(), state="running", stage="Collecting changes",
                task=project["task"], agent_summary=agent_summary, policies_json=policies, manifest_json=scan.files,
                baseline_label=f"{session['origin']}{commit}",
            )  # fmt: skip
        self.pool.submit(self._run, audit_id, project, session, scan)
        return audit_id

    def _run(self, audit_id: int, project: dict, session: dict, scan: Scan) -> None:
        try:
            self._steps(audit_id, project, session, scan)
        except Exception as error:
            log.exception("Audit %s failed", audit_id)
            message = error.message if isinstance(error, AppError) else "Detent could not finish this audit. Details are in the backend window."
            self.db.update("audits", audit_id, state="failed", stage="", error=message, finished_at=now())

    def _steps(self, audit_id: int, project: dict, session: dict, scan: Scan) -> None:
        audit = self.audit(audit_id)
        diffs = [self.diffs.file_diff(c, project, session) for c in self.diffs.net_changes(session, scan.files)]
        git = self._git_facts(project, session)

        self.db.update("audits", audit_id, stage="Running tests")
        tests = test_runner.run_tests(project["test_command"], Path(project["path"]), project["test_timeout"])
        self.save_test_run(project["id"], tests, audit_id)

        self.db.update("audits", audit_id, stage="Checking the changes")
        later = self.monitor.refresh(project["id"], None).files
        facts = Facts(
            diffs=diffs, policies=audit["policies"], tests=tests, agent_summary=audit["agent_summary"], unreadable=scan.unreadable,
            skipped_large=scan.skipped_large, changed_by_tests=[c.path for c in compare(scan.files, later)], git=git,
            git_message="" if session["git_commit"] else "This project has no Git baseline.",
            read={d.change.path: (self.monitor.snapshots.text(d.change.before), self.monitor.snapshots.text(d.change.after)) for d in diffs},
        )  # fmt: skip
        checks = run_checks(facts)
        with self.db.transaction():
            for diff in diffs:
                self._save_file(audit_id, diff, file_status(diff.change, checks))
            for check in checks:
                values = check.dict()
                self.db.insert("checks", audit_id=audit_id, evidence_json=values.pop("evidence"), files_json=values.pop("files"), **values)
                if check.status in (FAIL, WARNING):
                    self.db.insert("findings", audit_id=audit_id, **as_finding(check))

        if diffs:
            self.db.update("audits", audit_id, stage="Waiting for the AI analysis", ai_status="running")
            self._analyse(audit)
        else:
            self.db.update("audits", audit_id, ai_status="skipped", ai_message="There are no changes to analyse.")
        self._score(audit_id)
        self.db.update("audits", audit_id, state="done", stage="", finished_at=now(), review_status="pending" if diffs else "not_needed")

    def _git_facts(self, project: dict, session: dict) -> dict | None:
        if not session["git_commit"]:
            return None
        folder = Path(project["path"])
        try:
            kept, commits = self.git.commits_since(folder, session["git_commit"])
            changes = self.git.changed_since(folder, session["git_commit"])
            return {"changes": changes, "dirty": session["git_dirty"], "ignored": self.git.ignored(folder), "commits": commits, "history_kept": kept}
        except GitError:
            # The commit is gone, or Git stopped working. Both are worth a warning.
            return {"changes": {}, "dirty": [], "ignored": set(), "commits": [], "history_kept": False}

    def _save_file(self, audit_id: int, diff: FileDiff, status: str) -> None:
        change = diff.change
        self.db.insert(
            "audit_files", audit_id=audit_id, path=change.path, old_path=change.old_path, type=change.type, additions=diff.additions,
            deletions=diff.deletions, before_json=change.before, after_json=change.after, diff=diff.diff, diff_source=diff.source, note=diff.note,
            status=status,
        )  # fmt: skip

    def _analyse(self, audit: dict) -> None:
        """The checks above are already saved. Whatever happens here cannot change them."""
        files = self.db.all("SELECT * FROM audit_files WHERE audit_id = ?", audit["id"])
        checks = self.db.all("SELECT * FROM checks WHERE audit_id = ? ORDER BY id", audit["id"])
        try:
            details, findings = ai_auditor.review(self.ai, self.settings, audit, files, checks)
        except AppError as error:
            self.db.update("audits", audit["id"], ai_status="unavailable", ai_message=error.message)
            return
        except Exception:
            log.exception("The AI analysis of audit %s failed", audit["id"])
            self.db.update("audits", audit["id"], ai_status="unavailable", ai_message="The AI analysis stopped with an unexpected error. Details are in the backend window.")
            return
        with self.db.transaction():
            for finding in findings:
                self.db.insert("findings", audit_id=audit["id"], **finding)
            self.db.update("audits", audit["id"], ai_status="done", ai_message="", ai_json=details)

    def _score(self, audit_id: int) -> None:
        audit = self.audit(audit_id)
        findings = self.db.all("SELECT * FROM findings WHERE audit_id = ?", audit_id)
        tests = self.db.value("SELECT status FROM test_runs WHERE audit_id = ?", audit_id) or "not_executed"
        has_changes = bool(self.db.value("SELECT COUNT(*) FROM audit_files WHERE audit_id = ?", audit_id))
        self.db.update("audits", audit_id, risk_json=assess(findings, tests, audit["ai_status"], has_changes, load_rules(self.settings.risk_rules_path)))

    def retry_ai(self, audit_id: int) -> None:
        with self.db.transaction():
            audit = self.audit(audit_id)
            if audit["state"] != "done" or audit["ai_status"] != "unavailable":
                raise AppError("The AI analysis can only be repeated when it was unavailable.", 409, "not_possible")
            if audit["review_status"] in ("approved", "rejected"):
                raise AppError("This audit is already decided. Start a new audit instead.", 409, "decided")
            self.db.update("audits", audit_id, ai_status="running", ai_message="")

        def work() -> None:
            self._analyse(audit)
            self._score(audit_id)

        self.pool.submit(work)

    def save_test_run(self, project_id: int, tests: test_runner.TestResult, audit_id: int | None = None) -> int:
        return self.db.insert("test_runs", project_id=project_id, audit_id=audit_id, created_at=now(), **tests.dict())

    # --- Human review ---

    def decide(self, audit_id: int, decision: str, comment: str, reviewer: str, finding_ids: list[int], new_baseline: bool) -> None:
        with self.db.transaction():
            audit = self.audit(audit_id)
            if audit["state"] != "done" or audit["ai_status"] == "running":
                raise AppError("Wait until this audit has finished.", 409, "audit_running")
            findings = {f["id"]: f for f in self.db.all("SELECT * FROM findings WHERE audit_id = ?", audit_id)}
            if unknown := [i for i in finding_ids if i not in findings]:
                raise AppError(f"Finding {unknown[0]} does not belong to this audit.", 422, "unknown_finding")
            if decision == "accept_risk" and (not finding_ids or not comment.strip()):
                raise AppError("Choose at least one finding and write down why the risk is acceptable.", 422, "reason_missing")
            if decision == "comment" and not comment.strip():
                raise AppError("Write a comment first.", 422, "reason_missing")
            status = DECISIONS.get(decision, audit["review_status"])
            reviewed = finding_ids or (list(findings) if decision in DECISIONS else [])
            self.db.insert(
                "reviews", audit_id=audit_id, created_at=now(), reviewer=reviewer, decision=decision, comment=comment.strip(),
                findings_json=[{"id": i, "title": findings[i]["title"]} for i in reviewed], previous_status=audit["review_status"], new_status=status,
            )  # fmt: skip
            self.db.update("audits", audit_id, review_status=status)
            if decision == "accept_risk":
                for finding_id in finding_ids:
                    self.db.update("findings", finding_id, accepted=1)
                self._rescore_accepted(audit)
        if decision == "approve" and new_baseline:
            self.set_baseline(audit)

    def _rescore_accepted(self, audit: dict) -> None:
        """Accepting a risk keeps the original rules and score, and only lowers the open part."""
        findings = self.db.all("SELECT * FROM findings WHERE audit_id = ?", audit["id"])
        tests = self.db.value("SELECT status FROM test_runs WHERE audit_id = ?", audit["id"]) or "not_executed"
        self.db.update("audits", audit["id"], risk_json=assess(findings, tests, audit["ai_status"], True, RiskRules(**audit["risk"]["rules"])))

    def set_baseline(self, audit: dict) -> None:
        session = self.monitor.session(audit["project_id"])
        if session is None or session["id"] != audit["session_id"]:
            raise AppError("The decision is saved. The baseline stays as it is, because it was already replaced after this audit.", 409, "baseline_changed")
        self.monitor.baseline_from_audit(audit)

    # --- Reading ---

    def is_stale(self, audit: dict) -> bool:
        """True when the project changed again after this audit."""
        session = self.monitor.session(audit["project_id"])
        if session is None:
            return False
        seen: Manifest = audit["manifest"]
        current: Manifest = session["current"]
        return {p: e["sha"] for p, e in seen.items()} != {p: e["sha"] for p, e in current.items()}

    def full(self, audit_id: int) -> dict:
        audit = self.audit(audit_id)
        audit["stale"] = self.is_stale(audit)
        audit["files_monitored"] = len(audit.pop("manifest"))
        audit["project"] = self.db.one("SELECT id, name, path, removed_at FROM projects WHERE id = ?", audit["project_id"])
        audit["is_latest_baseline"] = (self.monitor.session(audit["project_id"]) or {}).get("id") == audit["session_id"]
        audit["files"] = self.db.all("SELECT * FROM audit_files WHERE audit_id = ? ORDER BY path", audit_id)
        audit["checks"] = self.db.all("SELECT * FROM checks WHERE audit_id = ? ORDER BY id", audit_id)
        audit["findings"] = self.findings(audit_id)
        audit["tests"] = self.db.one("SELECT * FROM test_runs WHERE audit_id = ?", audit_id)
        audit["reviews"] = self.db.all("SELECT * FROM reviews WHERE audit_id = ? ORDER BY id", audit_id)
        return audit

    def findings(self, audit_id: int) -> list[dict]:
        self.audit(audit_id)
        return self.db.all(
            "SELECT * FROM findings WHERE audit_id = ? ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, source DESC, id",
            audit_id,
        )

    def list(self, project_id: int | None = None) -> list[dict]:
        where = "WHERE a.project_id = ?" if project_id else ""
        return self.db.all(
            f"""SELECT a.id, a.project_id, p.name AS project_name, a.created_at, a.finished_at, a.state, a.stage, a.error, a.review_status, a.ai_status,
                a.risk_json, (SELECT COUNT(*) FROM audit_files f WHERE f.audit_id = a.id) AS changed_files,
                (SELECT COUNT(*) FROM checks c WHERE c.audit_id = a.id AND c.status = 'FAIL') AS failed,
                (SELECT COUNT(*) FROM checks c WHERE c.audit_id = a.id AND c.status = 'WARNING') AS warnings,
                (SELECT COUNT(*) FROM checks c WHERE c.audit_id = a.id AND c.status = 'PASS') AS passed,
                (SELECT COUNT(*) FROM findings f WHERE f.audit_id = a.id AND f.source = 'ai') AS ai_findings,
                (SELECT status FROM test_runs t WHERE t.audit_id = a.id) AS tests
                FROM audits a JOIN projects p ON p.id = a.project_id {where} ORDER BY a.id DESC LIMIT 500""",
            *([project_id] if project_id else []),
        )
