"""Watches project folders in the background. It runs in the backend, so a closed browser changes nothing."""

import logging
import threading
import time
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from ..config import Settings
from ..database.database import Database, now
from ..errors import AppError
from .change_detection import compare, count, snapshot_diff
from .git_service import GitService
from .snapshot_service import Manifest, Scan, SnapshotService, is_ignored

log = logging.getLogger("detent.monitor")
WANTED = {"created", "modified", "deleted", "moved"}
RETRY_SECONDS = 3


class Watcher(FileSystemEventHandler):
    """One project: collects events, waits until they stop, then asks for one comparison."""

    def __init__(self, service: "MonitoringService", project: dict):
        self.service, self.project_id = service, project["id"]
        self.root, self.ignored = Path(project["path"]), project["ignored"]
        self.debounce, self.reconcile = service.settings.debounce_seconds, service.settings.reconcile_seconds
        self.dirty: set[str] = set()
        self.last_event = 0.0
        self.signal = threading.Condition()
        self.stopped = False
        self.observer = None
        self.thread = threading.Thread(target=self._loop, name=f"detent-project-{self.project_id}", daemon=True)

    def start(self) -> None:
        self._observe()
        self.thread.start()

    def stop(self) -> None:
        with self.signal:
            self.stopped = True
            self.signal.notify_all()
        if self.thread is not threading.current_thread():
            self.thread.join(timeout=10)
        self._release()

    def _observe(self) -> None:
        if self.observer is None:
            observer = Observer()
            observer.schedule(self, str(self.root), recursive=True)
            observer.daemon = True
            observer.start()
            self.observer = observer

    def _release(self) -> None:
        observer, self.observer = self.observer, None
        if observer:
            observer.stop()
            observer.join(timeout=5)

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.event_type not in WANTED or (event.is_directory and event.event_type == "modified"):
            return
        paths = []
        for raw in (event.src_path, event.dest_path):
            try:
                path = Path(raw.decode() if isinstance(raw, bytes) else raw).relative_to(self.root).as_posix() if raw else ""
            except ValueError:
                continue
            if path and path != "." and not is_ignored(path + ("/x" if event.is_directory else ""), self.ignored):
                paths.append(path)
        if paths:
            with self.signal:
                self.dirty.update(paths)
                self.last_event = time.monotonic()
                self.signal.notify_all()

    def _loop(self) -> None:
        healthy = True
        while True:
            with self.signal:
                if not self.dirty and not self.stopped:
                    self.signal.wait(self.reconcile if healthy else min(RETRY_SECONDS, self.reconcile))
                # Many programs write a file in several steps. Wait for silence, but never longer than five seconds.
                first = time.monotonic()
                while self.dirty and not self.stopped and time.monotonic() - first < max(5, self.debounce):
                    rest = self.last_event + self.debounce - time.monotonic()
                    if rest <= 0:
                        break
                    self.signal.wait(rest)
                if self.stopped:
                    return
                fresh, self.dirty = self.dirty, set()
            try:
                self.service.refresh(self.project_id, fresh)
                if not healthy or self.observer is None or not self.observer.is_alive():
                    # The folder is back. The old observer still follows the folder that is gone.
                    self._release()
                    self._observe()
                healthy = True
            except AppError:
                healthy = False
            except Exception:  # The monitor must survive every surprise and try again.
                log.exception("The comparison of project %s failed", self.project_id)
                self.service.db.update("projects", self.project_id, problem="The last comparison failed. Detent tries again. Details are in the backend window.")
                healthy = False


class MonitoringService:
    def __init__(self, db: Database, settings: Settings, snapshots: SnapshotService, git: GitService):
        self.db, self.settings, self.snapshots, self.git = db, settings, snapshots, git
        self.watchers: dict[int, Watcher] = {}
        self._locks: dict[int, threading.RLock] = {}
        self._guard = threading.RLock()

    def lock(self, project_id: int) -> threading.RLock:
        with self._guard:
            return self._locks.setdefault(project_id, threading.RLock())

    def project(self, project_id: int) -> dict:
        project = self.db.one("SELECT * FROM projects WHERE id = ? AND removed_at IS NULL", project_id)
        if project is None:
            raise AppError("This project does not exist.", 404, "not_found")
        return project

    def session(self, project_id: int) -> dict | None:
        return self.db.one("SELECT * FROM sessions WHERE project_id = ? ORDER BY id DESC LIMIT 1", project_id)

    def resume_all(self) -> None:
        """After a restart of the backend: continue with every project that was being monitored."""
        for project in self.db.all("SELECT * FROM projects WHERE monitoring = 1 AND removed_at IS NULL"):
            try:
                self.start(project["id"])
            except AppError as error:
                self.db.update("projects", project["id"], problem=error.message)
                self._watch(project)

    def close(self) -> None:
        with self._guard:
            watchers, self.watchers = list(self.watchers.values()), {}
        for watcher in watchers:
            watcher.stop()

    # --- Start, stop, baseline ---

    def start(self, project_id: int, new_baseline: bool = False) -> None:
        """Starts watching. An existing baseline stays, so work done while Detent was off is still found."""
        project = self.project(project_id)
        with self.lock(project_id):
            if new_baseline or self.session(project_id) is None:
                self._new_session(project, "First baseline" if self.session(project_id) is None else "New baseline set by the user")
            else:
                self.refresh(project_id, set())
                self.db.run("UPDATE sessions SET stopped_at = NULL WHERE id = ?", self.session(project_id)["id"])
        self.db.update("projects", project_id, monitoring=1, problem="")
        self._watch(project)

    def stop(self, project_id: int) -> None:
        self.project(project_id)
        self._unwatch(project_id)
        self.db.update("projects", project_id, monitoring=0, problem="")
        if session := self.session(project_id):
            self.db.update("sessions", session["id"], stopped_at=now())

    def restart_watcher(self, project_id: int) -> None:
        project = self.project(project_id)
        if project["monitoring"]:
            self._unwatch(project_id)
            self._watch(project)

    def _watch(self, project: dict) -> None:
        with self._guard:
            if project["id"] in self.watchers:
                return
            watcher = self.watchers[project["id"]] = Watcher(self, project)
        try:
            watcher.start()
        except OSError:
            # The folder is missing right now. The loop keeps looking for it.
            watcher.observer = None
            watcher.thread.start()

    def _unwatch(self, project_id: int) -> None:
        with self._guard:
            watcher = self.watchers.pop(project_id, None)
        if watcher:
            watcher.stop()

    def _new_session(self, project: dict, origin: str) -> None:
        folder = Path(project["path"])
        scan = self.snapshots.scan(folder, project["ignored"])
        state = self.git.state(folder)
        with self.db.transaction():
            self._close_sessions(project["id"])
            self.db.insert(
                "sessions", project_id=project["id"], started_at=now(), origin=origin, git_commit=state.commit, git_branch=state.branch,
                git_dirty_json=state.dirty, baseline_json=scan.files, current_json=scan.files, unreadable_json=scan.unreadable,
            )  # fmt: skip
            self.db.update("projects", project["id"], last_scan_at=now())

    def baseline_from_audit(self, audit: dict) -> None:
        """Makes the state that a person approved the new baseline. Later, unseen changes stay visible."""
        project = self.project(audit["project_id"])
        with self.lock(project["id"]):
            scan = self.refresh(project["id"], None)
            state = self.git.state(Path(project["path"]))
            approved: Manifest = audit["manifest"]
            changed_later = {c for c in approved.keys() | scan.files.keys() if approved.get(c, {}).get("sha") != scan.files.get(c, {}).get("sha")}
            with self.db.transaction():
                self._close_sessions(project["id"])
                self.db.insert(
                    "sessions", project_id=project["id"], started_at=now(), origin=f"Approved in audit {audit['id']}", git_commit=state.commit,
                    git_branch=state.branch, git_dirty_json=sorted({*state.dirty, *changed_later}), baseline_json=approved,
                    current_json=scan.files, unreadable_json=scan.unreadable, stopped_at=None if project["monitoring"] else now(),
                )  # fmt: skip

    def _close_sessions(self, project_id: int) -> None:
        self.db.run("UPDATE sessions SET stopped_at = ? WHERE project_id = ? AND stopped_at IS NULL", now(), project_id)

    # --- Comparison ---

    def refresh(self, project_id: int, fresh: set[str] | None) -> Scan:
        """Compares the folder with the last known state and records what happened since then."""
        with self.lock(project_id):
            project = self.project(project_id)
            session = self.session(project_id)
            if session is None:
                raise AppError("Start monitoring first. Detent needs a baseline to compare with.", 409, "no_baseline")
            try:
                scan = self.snapshots.scan(Path(project["path"]), project["ignored"], session["current"], fresh)
            except AppError as error:
                self.db.update("projects", project_id, problem=error.message)
                raise
            changes = compare(session["current"], scan.files, self.snapshots.text)
            with self.db.transaction():
                for change in changes:
                    before, after = self.snapshots.text(change.before), self.snapshots.text(change.after)
                    additions = deletions = None
                    if before is not None or after is not None:
                        additions, deletions = count(snapshot_diff(change, before, after))
                    self.db.insert(
                        "changes", project_id=project_id, session_id=session["id"], path=change.path, old_path=change.old_path, type=change.type,
                        before_json=change.before, after_json=change.after, additions=additions, deletions=deletions, detected_at=now(),
                    )  # fmt: skip
                values = {"unreadable_json": scan.unreadable}
                if changes:
                    values["current_json"] = scan.files
                self.db.update("sessions", session["id"], **values)
                self.db.update("projects", project_id, last_scan_at=now(), problem="")
            return scan

    def ignored_changed(self, project_id: int, ignored: list[str]) -> None:
        """New ignore rules must not look like deleted or added files, so they apply to the stored states too."""
        with self.lock(project_id):
            session = self.session(project_id)
            if session is None:
                return
            project = self.project(project_id)
            keep = {p: {path: e for path, e in session[p].items() if not is_ignored(path, ignored)} for p in ("baseline", "current")}
            scan = self.snapshots.scan(Path(project["path"]), ignored, keep["current"], set())
            for path, entry in scan.files.items():
                if is_ignored(path, project["ignored"]):  # Watched again from now on.
                    keep["baseline"].setdefault(path, entry)
                    keep["current"].setdefault(path, entry)
            self.db.update("sessions", session["id"], baseline_json=keep["baseline"], current_json=keep["current"])
