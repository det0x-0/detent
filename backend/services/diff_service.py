"""Builds the net changes of a project since its baseline, each with a diff that is safe to show."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from .change_detection import Change, compare, count, snapshot_diff, why_no_diff
from .git_service import GitError, GitService
from .secrets import redact
from .snapshot_service import Manifest, SnapshotService


@dataclass
class FileDiff:
    change: Change
    diff: str
    source: str  # git | snapshot | none
    note: str
    additions: int | None
    deletions: int | None


class DiffService:
    def __init__(self, snapshots: SnapshotService, git: GitService):
        self.snapshots, self.git = snapshots, git
        self._counts: dict[tuple, tuple[int | None, int | None]] = {}

    def net_changes(self, session: dict, current: Manifest | None = None) -> list[Change]:
        return compare(session["baseline"], session["current"] if current is None else current, self.snapshots.text)

    def counts(self, change: Change) -> tuple[int | None, int | None]:
        """Added and removed lines. The interface asks often, so results are kept."""
        key = (change.before and change.before["sha"], change.after and change.after["sha"])
        if key not in self._counts:
            diff = self.file_diff(change, {}, None)
            self._counts[key] = (diff.additions, diff.deletions)
        return self._counts[key]

    def file_diff(self, change: Change, project: dict, session: dict | None) -> FileDiff:
        note = why_no_diff(change)
        if note:
            return FileDiff(change, "", "none", note, None, None)
        diff, source = self._git_diff(change, project, session) if session else "", "git"
        if not diff:
            before, after = self.snapshots.text(change.before), self.snapshots.text(change.after)
            if (change.before and before is None) or (change.after and after is None):
                return FileDiff(change, "", "none", "The stored content of this file is missing, so no diff can be shown.", None, None)
            diff, source = snapshot_diff(change, before, after), "snapshot"
        additions, deletions = count(diff)
        return FileDiff(change, redact(diff), source, "", additions, deletions)

    def _git_diff(self, change: Change, project: dict, session: dict) -> str:
        """Git's own diff, but only when Git and Detent look at exactly the same two versions of the file."""
        if not session["git_commit"] or any(p in session["git_dirty"] for p in change.paths):
            return ""
        folder = Path(project["path"])
        try:
            diff = self.git.diff(folder, session["git_commit"], change.paths)
            on_disk = hashlib.sha256((folder / change.path).read_bytes()).hexdigest() if (folder / change.path).is_file() else None
        except (GitError, OSError):
            return ""
        if on_disk != (change.after["sha"] if change.after else None) or "\ndiff --git " in diff:
            return ""
        return diff
