"""Matches project paths against the patterns that users write, for example "src/auth/" or "*.sql"."""

import re
from functools import lru_cache


@lru_cache(maxsize=2048)
def _compile(pattern: str) -> re.Pattern[str]:
    pattern = pattern.strip().replace("\\", "/").removeprefix("./")
    anchored = pattern.startswith("/") or "/" in pattern.strip("/")
    folder = pattern.endswith("/")
    body, i, pattern = "", 0, pattern.strip("/")
    while i < len(pattern):
        if pattern.startswith("**/", i):
            body, i = body + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            body, i = body + ".*", i + 2
        elif pattern[i] == "*":
            body, i = body + "[^/]*", i + 1
        elif pattern[i] == "?":
            body, i = body + "[^/]", i + 1
        else:
            body, i = body + re.escape(pattern[i]), i + 1
    start = "" if anchored else "(?:.*/)?"
    # A plain name also covers everything inside a folder of that name.
    return re.compile(f"{start}{body}{'/.*' if folder else '(?:/.*)?'}", re.I | re.S)


def matches(path: str, patterns: list[str]) -> str | None:
    """Returns the first pattern that covers the path. Upper and lower case count as equal, as on Windows."""
    return next((p for p in patterns if p.strip() and _compile(p).fullmatch(path)), None)
