"""Compares two manifests and builds diffs from stored contents."""

import difflib
import re
from collections.abc import Callable
from dataclasses import dataclass

from .snapshot_service import Manifest

SIMILAR = 0.6
MAX_PAIRS = 200


@dataclass
class Change:
    path: str
    type: str  # added | modified | deleted | renamed
    before: dict | None
    after: dict | None
    old_path: str | None = None

    @property
    def paths(self) -> list[str]:
        return [self.path] if not self.old_path else [self.old_path, self.path]


def compare(old: Manifest, new: Manifest, text: Callable[[dict | None], str | None] | None = None) -> list[Change]:
    """Lists the differences. A deleted and an added file with (almost) the same content count as one renamed file."""
    changes = [Change(p, "modified", old[p], new[p]) for p in old.keys() & new.keys() if old[p]["sha"] != new[p]["sha"]]
    deleted, added = sorted(old.keys() - new.keys()), sorted(new.keys() - old.keys())

    pairs: list[tuple[str, str]] = []
    for path in list(added):
        same = [d for d in deleted if old[d]["sha"] == new[path]["sha"] and new[path]["size"] > 0]
        if same:
            name = path.rsplit("/", 1)[-1]
            source = next((d for d in same if d.rsplit("/", 1)[-1] == name), same[0])
            pairs.append((source, path))
            deleted.remove(source)
            added.remove(path)
    if text and deleted and added and len(deleted) * len(added) <= MAX_PAIRS:
        scored = []
        for source in deleted:
            before = text(old[source])
            if not before or len(before) > 200_000:
                continue
            for path in added:
                after = text(new[path])
                if after and source.rsplit(".", 1)[-1] == path.rsplit(".", 1)[-1] and len(after) <= 200_000:
                    ratio = difflib.SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False).ratio()
                    if ratio >= SIMILAR:
                        scored.append((ratio, source, path))
        for _, source, path in sorted(scored, reverse=True):
            if source in deleted and path in added:
                pairs.append((source, path))
                deleted.remove(source)
                added.remove(path)

    changes += [Change(p, "renamed", old[s], new[p], s) for s, p in pairs]
    changes += [Change(p, "deleted", old[p], None) for p in deleted]
    changes += [Change(p, "added", None, new[p]) for p in added]
    return sorted(changes, key=lambda c: c.path)


def why_no_diff(change: Change) -> str:
    """Explains why a change has no line-by-line diff. Empty when it has one."""
    kinds = {e["kind"] for e in (change.before, change.after) if e}
    if "secret" in kinds:
        return "This file can hold secrets. Detent compares it by hash only and never stores, shows or sends its content."
    if "large" in kinds:
        return "This file is too large for a line-by-line diff. The change was detected by hash."
    if "link" in kinds:
        return "This is a link to another place. Only its target was compared."
    if "binary" in kinds:
        return "This is a binary file. The change was detected by hash."
    return ""


def snapshot_diff(change: Change, before: str | None, after: str | None) -> str:
    """A unified diff in the format of Git, made from stored contents."""
    old, new = (before or "").splitlines(), (after or "").splitlines()
    old_name = "/dev/null" if change.before is None else f"a/{change.old_path or change.path}"
    new_name = "/dev/null" if change.after is None else f"b/{change.path}"
    lines = list(difflib.unified_diff(old, new, old_name, new_name, lineterm="", n=3))
    if not lines and before != after:
        return "@@ -0,0 +0,0 @@\n Only line endings or invisible characters at the edges of lines changed."
    return "\n".join(lines)


_HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def changed_lines(diff: str) -> list[tuple[str, int, str]]:
    """Every added or removed line as (sign, line number, content). Removed lines have their old number."""
    result, old, new, inside = [], 0, 0, False
    for line in diff.split("\n"):
        if match := _HUNK.match(line):
            old, new, inside = int(match[1]), int(match[2]), True
        elif not inside:
            continue
        elif line.startswith("+"):
            result.append(("+", new, line[1:]))
            new += 1
        elif line.startswith("-"):
            result.append(("-", old, line[1:]))
            old += 1
        elif line.startswith("diff --git "):
            inside = False
        elif not line.startswith("\\"):
            old, new = old + 1, new + 1
    return result


def count(diff: str) -> tuple[int, int]:
    signs = [sign for sign, _, _ in changed_lines(diff)]
    return signs.count("+"), signs.count("-")
