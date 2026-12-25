"""Reads a project folder into a manifest (path, hash, size) and keeps file contents for later diffs."""

import hashlib
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path

from ..errors import AppError
from .patterns import matches
from .secrets import is_secret_path

IGNORED_FOLDERS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".tox", ".idea", ".hg", ".svn",
}  # fmt: skip
IGNORED_FILES = ["*.pyc", "*.pyo", ".DS_Store", "Thumbs.db", "desktop.ini", ".coverage", "*.swp", "*~"]
LARGE_BINARY_BYTES = 1_000_000

# path -> {"sha": ..., "size": ..., "kind": "text" | "binary" | "secret" | "large" | "link"}
Manifest = dict[str, dict]


class FolderUnavailable(AppError):
    def __init__(self, message: str):
        super().__init__(message, 409, "folder_unavailable")


@dataclass
class Scan:
    files: Manifest
    unreadable: list[str] = field(default_factory=list)
    skipped_large: list[str] = field(default_factory=list)


def is_ignored(path: str, extra: list[str]) -> bool:
    parts = path.split("/")
    return any(p.lower() in IGNORED_FOLDERS for p in parts[:-1]) or bool(matches(path, IGNORED_FILES) or matches(path, extra))


def decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


class SnapshotService:
    def __init__(self, store: Path, max_content_bytes: int, max_files: int):
        self.store = store.resolve()
        self.blobs = self.store / "blobs"
        self.blobs.mkdir(parents=True, exist_ok=True)
        self.max_content, self.max_files = max_content_bytes, max_files
        # (path, size, time of last change) -> entry. It saves reading unchanged files in the regular comparison.
        self._cache: dict[str, tuple[tuple, dict]] = {}

    def scan(self, root: Path, ignored: list[str], previous: Manifest | None = None, fresh: set[str] | None = None) -> Scan:
        """Reads the folder. With fresh=None every file is read again; otherwise only those files and changed ones.

        A file or folder that cannot be read keeps its previous entry, so a locked file never looks deleted.
        """
        previous = previous or {}
        result = Scan({})
        try:
            if not stat.S_ISDIR(os.stat(root).st_mode):
                raise FolderUnavailable(f"{root} is not a folder.")
            os.listdir(root)
        except OSError as error:
            raise FolderUnavailable(f"The folder {root} cannot be opened. It may have been moved, deleted or locked.") from error

        def keep_folder(error: OSError) -> None:
            if isinstance(error, FileNotFoundError):
                return  # Deleted while we were looking.
            folder = Path(error.filename).relative_to(root).as_posix()
            result.unreadable.append(f"{folder}/")
            result.files.update({p: e for p, e in previous.items() if p.startswith(f"{folder}/")})

        for folder, subfolders, names in os.walk(root, onerror=keep_folder):
            here = Path(folder)
            subfolders[:] = [n for n in subfolders if self._enter(here / n, root, ignored)]
            links = [n for n in os.listdir(here) if (here / n).is_symlink() and (here / n).is_dir()] if here.exists() else []
            for name in [*names, *links]:
                path = (here / name).relative_to(root).as_posix()
                if is_ignored(path, ignored):
                    continue
                if len(result.files) >= self.max_files:
                    raise AppError(f"The folder has more than {self.max_files} files. Choose a smaller folder or ignore some paths.", 422, "too_big")
                try:
                    entry = self._read(here / name, path, fresh is None or path in fresh)
                except FileNotFoundError:
                    continue
                except OSError:
                    result.unreadable.append(path)
                    if path in previous:
                        result.files[path] = previous[path]
                    continue
                if entry is None:
                    result.skipped_large.append(path)
                else:
                    result.files[path] = entry
        if not root.exists():
            raise FolderUnavailable(f"The folder {root} disappeared.")
        return result

    def _enter(self, folder: Path, root: Path, ignored: list[str]) -> bool:
        if folder.name.lower() in IGNORED_FOLDERS or folder.is_symlink():
            return False
        if hasattr(folder, "is_junction") and folder.is_junction():
            return False
        # Detent never watches its own database. Every record would cause the next one.
        return folder.resolve() != self.store and not matches(folder.relative_to(root).as_posix() + "/x", [p for p in ignored if p.endswith("/")])

    def _read(self, file: Path, path: str, read_again: bool) -> dict | None:
        info = os.lstat(file)
        if stat.S_ISLNK(info.st_mode):
            # A link is recorded as a link. Its target can be outside the project.
            target = os.readlink(file)
            return {"sha": hashlib.sha256(target.encode()).hexdigest(), "size": len(target), "kind": "link"}
        if not stat.S_ISREG(info.st_mode):
            return None
        mark = (info.st_size, info.st_mtime_ns)
        known = self._cache.get(str(file))
        if known and known[0] == mark and not read_again:
            return known[1]
        if info.st_size > self.max_content:
            entry = self._hash_large(file, path, info.st_size)
        else:
            data = file.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            kind = "secret" if is_secret_path(path) else "binary" if b"\0" in data[:8192] else "text"
            if kind == "binary" and len(data) > LARGE_BINARY_BYTES:
                return None
            entry = {"sha": sha, "size": len(data), "kind": kind}
            if kind == "text":
                self._save(sha, data)
        self._cache[str(file)] = (mark, entry)
        return entry

    def _hash_large(self, file: Path, path: str, size: int) -> dict | None:
        digest = hashlib.sha256()
        with file.open("rb") as stream:
            first = stream.read(8192)
            if b"\0" in first and not is_secret_path(path):
                return None
            digest.update(first)
            while block := stream.read(1 << 20):
                digest.update(block)
        return {"sha": digest.hexdigest(), "size": size, "kind": "secret" if is_secret_path(path) else "large"}

    def _save(self, sha: str, data: bytes) -> None:
        target = self.blobs / sha[:2] / sha
        if target.exists():
            return
        target.parent.mkdir(exist_ok=True)
        temporary = target.with_suffix(f".{os.getpid()}.{id(data)}.tmp")
        temporary.write_bytes(data)
        temporary.replace(target)

    def text(self, entry: dict | None) -> str | None:
        """The stored content of a text file. None means that there is no content to show."""
        if entry is None or entry["kind"] != "text":
            return None
        try:
            return decode((self.blobs / entry["sha"][:2] / entry["sha"]).read_bytes())
        except OSError:
            return None
