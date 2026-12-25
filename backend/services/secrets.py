"""Decides what is secret. Secret files are compared by hash only: their content is never stored, shown or sent."""

import re
from fnmatch import fnmatch
from pathlib import PurePosixPath

SECRET_NAMES = [
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore", "*.kdbx", "*.ppk", "*.asc", "*.gpg",
    "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*", "credentials", "credentials.*", "secrets.*", "secret.*", "*credentials*.json",
    "service-account*.json", "service_account*.json", "client_secret*.json", ".npmrc", ".pypirc", ".netrc", "_netrc", ".htpasswd",
    ".git-credentials", ".pgpass", ".dockercfg", "*.tfvars", "*.tfstate", "*.tfstate.*", "local.settings.json",
]  # fmt: skip
SECRET_FOLDERS = {".ssh", ".aws", ".gnupg", ".azure", ".kube", "secrets", ".secrets"}
SAFE_NAMES = {".env.example", ".env.sample", ".env.template", ".env.dist"}

HIDDEN = "[hidden by Detent]"

_TOKENS = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|(?:AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{16,}"
    r"|AIza[A-Za-z0-9_-]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}|(?:sk|rk|pk)_live_[A-Za-z0-9]{10,}|npm_[A-Za-z0-9]{30,}"
    r"|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})"
)
_WORD = r"(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret|auth[_-]?key|connection[_-]?string)"
# password = "value"   |   "api_key": "value"
_QUOTED = re.compile(rf"(?i)([\"']?[\w.-]*{_WORD}[\w-]*[\"']?\s*(?::\s*\w+\s*)?[:=]\s*[brf]?)([\"'])([^\"'\n]{{6,}})\2")
# PASSWORD=value up to the end of the line, as in a settings file. The name is upper case.
_BARE = re.compile(r"(?m)(^[+\- ]?\s*(?:export )?[A-Z0-9_]*(?:PASSWORD|SECRET|TOKEN|API_KEY|ACCESS_KEY|PRIVATE_KEY)[A-Z0-9_]*(?:=|:\s+))([^\s\"'(){}\[\]$,]{6,})[ \t]*$")
_URL_LOGIN = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s/:@\"']*:)([^\s/@\"']{3,})(@)", re.I)
_KEY_BODY = re.compile(r"^([+\- ]?\s*[\"']?)[A-Za-z0-9+/=]{48,}([\"',\\n\s]*)$")
_FAKE = re.compile(r"(?i)^(?:your[_-]|example|changeme|placeholder|dummy|test|xxx|<|\$\{|\{\{|\*{3})|_here$|os\.environ|process\.env")


def is_secret_path(path: str) -> bool:
    pure = PurePosixPath(path.lower())
    if pure.name in SAFE_NAMES:
        return False
    return any(part in SECRET_FOLDERS for part in pure.parts[:-1]) or any(fnmatch(pure.name, p) for p in SECRET_NAMES)


def redact(text: str) -> str:
    """Replaces values that look like passwords or keys. The names around them stay readable."""
    text = _TOKENS.sub(HIDDEN, text)
    text = _QUOTED.sub(lambda m: f"{m[1]}{m[2]}{HIDDEN}{m[2]}", text)
    text = _BARE.sub(lambda m: f"{m[1]}{HIDDEN}", text)
    text = _URL_LOGIN.sub(lambda m: f"{m[1]}{HIDDEN}{m[3]}", text)
    return "\n".join(_KEY_BODY.sub(lambda m: f"{m[1]}{HIDDEN}{m[2]}", line) for line in text.split("\n"))


def has_secret(line: str) -> bool:
    """True when a line seems to contain a real password or key, not a placeholder."""
    if "PRIVATE KEY-----" in line or _TOKENS.search(line):
        return True
    match = _QUOTED.search(line)
    return bool(match and " " not in match[3] and not _FAKE.search(match[3]))
