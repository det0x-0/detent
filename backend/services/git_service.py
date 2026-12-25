"""Reads Git. Every command here only looks: nothing writes to the user's repository or its index."""

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


@dataclass
class GitState:
    usable: bool
    message: str
    commit: str | None = None
    branch: str | None = None
    dirty: list[str] = field(default_factory=list)


class GitError(Exception):
    pass


class GitService:
    def _run(self, folder: Path, *args: str, timeout: float = 30) -> str:
        # No optional locks, no file system monitor and no external diff programs from the repository's own settings.
        command = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false", "-C", str(folder), *args]
        environment = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
        environment.update(GIT_TERMINAL_PROMPT="0", LC_ALL="C")
        try:
            done = subprocess.run(command, capture_output=True, timeout=timeout, env=environment, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except FileNotFoundError as error:
            raise GitError("Git is not installed or not on the PATH.") from error
        except (subprocess.TimeoutExpired, OSError) as error:
            raise GitError("Git did not answer.") from error
        if done.returncode != 0:
            raise GitError(done.stderr.decode("utf-8", "replace").strip()[:300] or "Git reported an error.")
        return done.stdout.decode("utf-8", "replace")

    def state(self, folder: Path) -> GitState:
        try:
            inside = self._run(folder, "rev-parse", "--is-inside-work-tree").strip()
        except GitError as error:
            text = str(error)
            if "not a git repository" in text:
                return GitState(False, "No Git repository. Detent uses file snapshots only.")
            if "dubious ownership" in text:
                return GitState(False, "Git refuses this folder because another user owns it. Detent uses file snapshots only.")
            return GitState(False, f"Git cannot be used here ({text}). Detent uses file snapshots only.")
        if inside != "true":
            return GitState(False, "This is not a Git working folder. Detent uses file snapshots only.")
        try:
            commit = self._run(folder, "rev-parse", "--verify", "HEAD").strip()
        except GitError:
            return GitState(False, "The Git repository has no commit yet. Detent uses file snapshots only.")
        try:
            branch = self._run(folder, "rev-parse", "--abbrev-ref", "HEAD").strip()
            return GitState(True, "Git repository", commit, branch, sorted(self.changed_since(folder, commit)))
        except GitError as error:
            return GitState(False, f"Git cannot be used here ({error}). Detent uses file snapshots only.")

    def changed_since(self, folder: Path, commit: str) -> dict[str, str]:
        """Paths that differ from a commit, with A, M, D or T. New files that Git does not track yet count as added."""
        parts = self._run(folder, "diff", "--name-status", "--no-renames", "--no-ext-diff", "--no-textconv", "--relative", "-z", commit, "--", ".").split("\0")
        result = {parts[i + 1]: parts[i][:1] for i in range(0, len(parts) - 1, 2)}
        for path in self._run(folder, "ls-files", "--others", "--exclude-standard", "-z", "--", ".").split("\0"):
            if path:
                result[path] = "A"
        return result

    def ignored(self, folder: Path) -> set[str]:
        """Files that .gitignore hides from Git."""
        return {p for p in self._run(folder, "ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--", ".").split("\0") if p}

    def diff(self, folder: Path, commit: str, paths: list[str]) -> str:
        """The diff of some files between a commit and the files on disk, without Git's header lines."""
        text = self._run(folder, "diff", "-M", "--no-color", "--no-ext-diff", "--no-textconv", "--relative", "--unified=3", commit, "--", *(f":(literal){p}" for p in paths))
        lines = text.replace("\r\n", "\n").rstrip("\n").split("\n")
        start = next((i for i, line in enumerate(lines) if line.startswith("--- ")), None)
        return "\n".join(line.rstrip("\r") for line in lines[start:]) if start is not None else ""

    def commits_since(self, folder: Path, commit: str) -> tuple[bool, list[str]]:
        """(the old commit is still part of the history, commits made since then)."""
        try:
            self._run(folder, "merge-base", "--is-ancestor", commit, "HEAD")
        except GitError:
            return False, []
        return True, [line for line in self._run(folder, "log", "--oneline", "--no-decorate", "-n", "50", f"{commit}..HEAD").split("\n") if line]
