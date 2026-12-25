"""Reads package names from dependency files."""

import json
import re
import tomllib
from fnmatch import fnmatch

PARSED = ["requirements*.txt", "package.json", "pyproject.toml"]
# These are recognised as dependency files, but their content is not read in detail.
OTHERS = [
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "pipfile", "pipfile.lock", "setup.py", "setup.cfg", "go.mod",
    "go.sum", "cargo.toml", "cargo.lock", "gemfile", "gemfile.lock", "composer.json", "pom.xml", "build.gradle", "build.gradle.kts", "*.csproj",
]  # fmt: skip


def kind(path: str) -> str | None:
    name = path.rsplit("/", 1)[-1].lower()
    if any(fnmatch(name, p) for p in PARSED) or (path.lower().endswith(".txt") and "requirements/" in path.lower()):
        return "parsed"
    return "other" if any(fnmatch(name, p) for p in OTHERS) else None


def _python(line: str) -> tuple[str, str] | None:
    match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*([^#;]*)", line)
    return (re.sub(r"[-_.]+", "-", match[1]).lower(), match[3].strip()) if match else None


def parse(path: str, text: str | None) -> dict[str, str] | None:
    """Package name -> wanted version. None when the file cannot be read as what it should be."""
    if text is None:
        return {}
    name = path.rsplit("/", 1)[-1].lower()
    try:
        if name == "package.json":
            data = json.loads(text)
            groups = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
            return {package: str(version) for g in groups for package, version in (data.get(g) or {}).items()}
        if name == "pyproject.toml":
            data = tomllib.loads(text)
            project = data.get("project", {})
            lines = [*project.get("dependencies", []), *(x for g in project.get("optional-dependencies", {}).values() for x in g)]
            lines += [x for g in data.get("dependency-groups", {}).values() for x in g if isinstance(x, str)]
            lines += data.get("build-system", {}).get("requires", [])
            result = dict(filter(None, map(_python, lines)))
            poetry = data.get("tool", {}).get("poetry", {})
            for group in [poetry.get("dependencies", {}), poetry.get("dev-dependencies", {}), *(g.get("dependencies", {}) for g in poetry.get("group", {}).values())]:
                result.update({k.lower(): str(v) for k, v in group.items() if k.lower() != "python"})
            return result
    except (ValueError, AttributeError, TypeError):
        return None
    result = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-") or "://" in line.split(" @ ")[0]:
            result[line] = ""  # An option or an address, for example "-r other.txt" or "git+https://...".
        elif parsed := _python(line):
            result[parsed[0]] = parsed[1]
    return result
