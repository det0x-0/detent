"""The deterministic checks. The same changes always give the same results, and no AI is involved."""

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from . import dependencies
from .change_detection import Change, changed_lines
from .diff_service import FileDiff
from .patterns import matches
from .secrets import has_secret, is_secret_path, redact
from .test_runner import TestResult

PASS, WARNING, FAIL, SKIPPED = "PASS", "WARNING", "FAIL", "SKIPPED"
ORDER = {SKIPPED: 0, PASS: 1, WARNING: 2, FAIL: 3}
MAX_EVIDENCE = 25

# What a policy can ask for. "guidance" can only be judged by a person or the AI.
POLICY_KINDS = ("protected_files", "protected_lines", "no_delete", "allowed_scope", "no_new_dependencies", "keep_endpoints", "guidance")

SECURITY_FILES = [
    ".github/workflows/", ".gitlab-ci.yml", "Jenkinsfile", "security.*", "security_*.*", "*_security.*", "cors.*", "csp.*", "permissions.*", "iam.*",
    "firewall.*", "nginx.conf", ".htaccess", "web.config", "Dockerfile", "docker-compose*.yml", ".gitignore", ".gitattributes", ".pre-commit-config.yaml",
    "SECURITY.md", "CODEOWNERS",
]  # fmt: skip
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|spec)/.*\.\w+$|(^|/)(test_[^/]*|[^/]*_test|[^/]*\.(test|spec)|conftest)\.\w+$", re.I)
TEST_CASE = re.compile(r"^\s*(?:async\s+)?def\s+test\w*\s*\(|\b(?:it|test)(?:\.\w+)?\s*\(\s*[\"'`]", re.M)
ASSERTION = re.compile(r"\bassert\b|\bexpect\s*\(|\bself\.assert\w+|\bpytest\.raises\b")
SKIP = re.compile(r"@pytest\.mark\.(?:skip|xfail)|\bpytest\.skip\(|@unittest\.skip|\b(?:it|test|describe)\.(?:skip|todo)\b|\bx(?:it|describe)\s*\(")
ENDPOINT = re.compile(r"(?:@\w+|\b(?:app|router|api|server|bp))\.(get|post|put|patch|delete|route|api_route|websocket)\(\s*[\"'`]([^\"'`\n]*)[\"'`]")
CODE = re.compile(r"\.(py|js|mjs|cjs|ts|jsx|tsx)$", re.I)


@dataclass
class Check:
    key: str
    name: str
    status: str
    explanation: str
    evidence: list[dict] = field(default_factory=list)  # {"path", "line", "text"}
    files: list[str] = field(default_factory=list)
    severity: str | None = None
    policy: str | None = None

    def dict(self) -> dict:
        return asdict(self)


@dataclass
class Facts:
    """Everything that the checks may look at. It is collected before the first check runs."""

    diffs: list[FileDiff]
    policies: list[dict]
    read: dict[str, tuple[str | None, str | None]]  # path -> (content before, content after)
    tests: TestResult
    agent_summary: str = ""
    unreadable: list[str] = field(default_factory=list)
    skipped_large: list[str] = field(default_factory=list)
    changed_by_tests: list[str] = field(default_factory=list)
    git: dict | None = None  # {"changes", "dirty", "ignored", "commits", "history_kept"}
    git_message: str = ""

    @property
    def changes(self) -> list[Change]:
        return [d.change for d in self.diffs]


def describe(diff: FileDiff) -> str:
    change = diff.change
    text = f"renamed from {change.old_path}" if change.type == "renamed" else change.type
    return text if diff.additions is None else f"{text} (+{diff.additions} −{diff.deletions})"


def file_evidence(diff: FileDiff, lines: int = 6) -> list[dict]:
    result = [{"path": diff.change.path, "line": None, "text": describe(diff)}]
    if diff.change.type in ("modified", "renamed"):
        result += [{"path": diff.change.path, "line": n, "text": f"{sign} {text.strip()}"[:240]} for sign, n, text in changed_lines(diff.diff) if text.strip()][:lines]
    return result


def _of_kind(facts: Facts, kind: str) -> list[dict]:
    return [p for p in facts.policies if p["kind"] == kind]


def _not_set(key: str, name: str, what: str) -> Check:
    return Check(key, name, SKIPPED, f"Not run: {what}")


def protected_files(facts: Facts) -> list[Check]:
    policies, name = _of_kind(facts, "protected_files"), "Protected files"
    if not policies:
        return [_not_set("protected_files", name, "no policy names protected files.")]
    result = []
    for policy in policies:
        hits = [d for d in facts.diffs if any(matches(p, policy["patterns"]) for p in d.change.paths)]
        covered = ", ".join(policy["patterns"])
        if hits:
            text = f"{len(hits)} protected file{'s were' if len(hits) > 1 else ' was'} changed. This policy protects: {covered}."
            result.append(Check("protected_files", name, FAIL, text, [e for d in hits for e in file_evidence(d)], [d.change.path for d in hits], policy["severity"], policy["text"]))
        else:
            result.append(Check("protected_files", name, PASS, f"No change touches the protected files ({covered}).", policy=policy["text"]))
    return result


def protected_lines(facts: Facts) -> list[Check]:
    result = []
    for policy in _of_kind(facts, "protected_lines"):
        evidence, files, unread = [], [], []
        for diff in facts.diffs:
            change = diff.change
            if change.before is None or (policy["patterns"] and not matches(change.old_path or change.path, policy["patterns"])):
                continue
            before, after = facts.read[change.path]
            if before is None or (change.after is not None and after is None):
                if policy["patterns"]:
                    unread.append(change.path)
                continue
            remaining = Counter(line.strip() for line in (after or "").splitlines())
            for number, line in enumerate(before.splitlines(), 1):
                text = line.strip()
                if not text or (policy["terms"] and not any(t in text for t in policy["terms"])):
                    continue
                if remaining[text] > 0:
                    remaining[text] -= 1
                else:
                    evidence.append({"path": change.path, "line": number, "text": redact(f"- {text}")[:240]})
                    files.append(change.path)
        name = "Protected lines"
        if evidence:
            text = f"{len(evidence)} protected line{'s' if len(evidence) > 1 else ''} of the baseline {'are' if len(evidence) > 1 else 'is'} gone or changed."
            result.append(Check("protected_lines", name, FAIL, text, evidence, sorted(set(files)), policy["severity"], policy["text"]))
        elif unread:
            result.append(Check("protected_lines", name, WARNING, "These changed files have no readable content, so the lines could not be checked.", files=unread, severity="medium", policy=policy["text"]))
        else:
            result.append(Check("protected_lines", name, PASS, "Every protected line is still there.", policy=policy["text"]))
    return result


def scope(facts: Facts) -> list[Check]:
    policies, name = _of_kind(facts, "allowed_scope"), "Scope"
    if not policies:
        return [_not_set("scope", name, "no policy sets an allowed scope.")]
    allowed = [p for policy in policies for p in policy["patterns"]]
    worst = min(policies, key=lambda p: ("critical", "high", "medium", "low").index(p["severity"]))
    outside = [d for d in facts.diffs if not all(matches(p, allowed) for p in d.change.paths)]
    if outside:
        text = f"{len(outside)} changed file{'s are' if len(outside) > 1 else ' is'} outside the allowed scope ({', '.join(allowed)})."
        return [Check("scope", name, FAIL, text, [e for d in outside for e in file_evidence(d, 0)], [d.change.path for d in outside], worst["severity"], worst["text"])]
    return [Check("scope", name, PASS, f"Every change is inside the allowed scope ({', '.join(allowed)}).", policy=worst["text"])]


def deletions(facts: Facts) -> list[Check]:
    gone = [d for d in facts.diffs if d.change.type in ("deleted", "renamed")]
    policies, result = _of_kind(facts, "no_delete"), []
    for policy in policies:
        hits = [d for d in gone if not policy["patterns"] or matches(d.change.old_path or d.change.path, policy["patterns"])]
        if hits:
            text = f"{len(hits)} file{'s' if len(hits) > 1 else ''} that must stay {'were' if len(hits) > 1 else 'was'} deleted or moved."
            result.append(Check("deletions", "Deleted files", FAIL, text, [e for d in hits for e in file_evidence(d, 0)], [d.change.path for d in hits], policy["severity"], policy["text"]))
        else:
            result.append(Check("deletions", "Deleted files", PASS, "No file covered by this policy was deleted or moved.", policy=policy["text"]))
    if policies:
        return result
    deleted = [d for d in gone if d.change.type == "deleted"]
    if deleted:
        return [Check("deletions", "Deleted files", WARNING, "Files were deleted. No policy forbids it, but it deserves a look.", [e for d in deleted for e in file_evidence(d, 0)], [d.change.path for d in deleted], "medium")]
    return [Check("deletions", "Deleted files", PASS, "No file was deleted.")]


def dependency_changes(facts: Facts) -> list[Check]:
    policies, name = _of_kind(facts, "no_new_dependencies"), "Dependencies"
    new, other, files = [], [], set()
    for diff in facts.diffs:
        change = diff.change
        kind = dependencies.kind(change.path)
        if kind is None:
            continue
        before_text, after_text = facts.read[change.path]
        before, after = (dependencies.parse(change.path, t) for t in (before_text, after_text)) if kind == "parsed" else (None, None)
        if before is None or after is None:
            why = "the file cannot be read as a dependency list" if kind == "parsed" else "the packages in this file are not read in detail"
            other.append({"path": change.path, "line": None, "text": f"{describe(diff)}; {why}"})
            files.add(change.path)
            continue
        for package in sorted(after.keys() - before.keys()):
            new.append({"path": change.path, "line": None, "text": redact(f"new: {package} {after[package]}".strip())})
            files.add(change.path)
        for package in sorted(before.keys() - after.keys()):
            other.append({"path": change.path, "line": None, "text": redact(f"removed: {package}")})
            files.add(change.path)
        for package in sorted(p for p in before.keys() & after.keys() if before[p] != after[p]):
            other.append({"path": change.path, "line": None, "text": redact(f"changed: {package} {before[package] or 'any version'} to {after[package] or 'any version'}")})
            files.add(change.path)
    if new and policies:
        return [Check("dependencies", name, FAIL, "New dependencies were added although a policy forbids it.", new + other, sorted(files), policies[0]["severity"], policies[0]["text"])]
    if new or other:
        text = "New dependencies were added. Check who publishes them and whether they are needed." if new else "Dependency files changed. No new package was recognised."
        return [Check("dependencies", name, WARNING, text, new + other, sorted(files), "medium" if new else "low")]
    return [Check("dependencies", name, PASS, "No dependency was added, removed or changed.", policy=policies[0]["text"] if policies else None)]


def configuration(facts: Facts) -> list[Check]:
    secret = [d for d in facts.diffs if any(is_secret_path(p) for p in d.change.paths)]
    security = [d for d in facts.diffs if d not in secret and any(matches(p, SECURITY_FILES) for p in d.change.paths)]
    result = []
    if secret or security:
        evidence = [{"path": d.change.path, "line": None, "text": f"{describe(d)}; the content is hidden"} for d in secret] + [e for d in security for e in file_evidence(d, 4)]
        text = "Files for secrets or environment settings changed." if secret else "Files that influence security or automation changed."
        result.append(Check("configuration", "Sensitive configuration", WARNING, text, evidence, [d.change.path for d in secret + security], "high" if secret else "medium"))
    else:
        result.append(Check("configuration", "Sensitive configuration", PASS, "No secrets file, environment file or security setting changed."))

    leaks = []
    for diff in facts.diffs:
        if diff.source == "none":
            continue
        before, after = facts.read[diff.change.path]
        old = {line.strip() for line in (before or "").splitlines()}
        for number, line in enumerate((after or "").splitlines(), 1):
            if line.strip() not in old and has_secret(line):
                shown = "the start of a private key" if "PRIVATE KEY-----" in line else redact(line.strip())[:240]
                leaks.append({"path": diff.change.path, "line": number, "text": f"+ {shown}"})
    if leaks:
        text = "New lines seem to contain a real password or key. Values are hidden here."
        result.append(Check("secrets_in_code", "Secrets in code", FAIL, text, leaks, sorted({e["path"] for e in leaks}), "high"))
    else:
        result.append(Check("secrets_in_code", "Secrets in code", PASS, "No password or key was recognised in new lines."))
    return result


def endpoints(facts: Facts) -> list[Check]:
    policies, name = _of_kind(facts, "keep_endpoints"), "API endpoints"
    before, after = {}, set()
    for diff in facts.diffs:
        if not CODE.search(diff.change.path) or TEST_FILE.search(diff.change.path):
            continue
        old, new = facts.read[diff.change.path]
        for number, line in enumerate((old or "").splitlines(), 1):
            for method, address in ENDPOINT.findall(line):
                before.setdefault((method, address), {"path": diff.change.path, "line": number, "text": f"- {line.strip()}"[:240]})
        after |= set(ENDPOINT.findall(new or ""))
    gone = [evidence for endpoint, evidence in before.items() if endpoint not in after]
    if gone:
        text = f"{len(gone)} endpoint{'s' if len(gone) > 1 else ''} of the baseline can no longer be found in the changed files."
        files = sorted({e["path"] for e in gone})
        if policies:
            return [Check("endpoints", name, FAIL, text, gone, files, policies[0]["severity"], policies[0]["text"])]
        return [Check("endpoints", name, WARNING, text, gone, files, "medium")]
    return [Check("endpoints", name, PASS, "No endpoint was removed from the changed files.", policy=policies[0]["text"] if policies else None)]


def test_changes(facts: Facts) -> list[Check]:
    """Passing tests prove little when the same agent weakened them."""
    evidence, files = [], []
    for diff in facts.diffs:
        change = diff.change
        old, new = facts.read[change.path]
        notes = []
        if TEST_FILE.search(change.old_path or change.path):
            if change.type == "deleted":
                notes.append("test file deleted")
            elif old is not None and new is not None:
                for pattern, word in ((TEST_CASE, "test cases"), (ASSERTION, "assertions")):
                    a, b = len(pattern.findall(old)), len(pattern.findall(new))
                    if b < a:
                        notes.append(f"{word}: {a} before, {b} now")
            if new and len(SKIP.findall(new)) > len(SKIP.findall(old or "")):
                notes.append("tests are now skipped")
        if change.path.rsplit("/", 1)[-1] == "package.json" and old and new:
            try:
                a, b = (json.loads(t).get("scripts", {}).get("test") for t in (old, new))
                if a != b:
                    notes.append(f'test script changed from "{a}" to "{b}"')
            except (ValueError, AttributeError):
                pass
        evidence += [{"path": change.path, "line": None, "text": n} for n in notes]
        files += [change.path] if notes else []
    if evidence:
        return [Check("test_changes", "Weakened tests", WARNING, "The changes reduce what the tests cover, so passing tests prove less than before.", evidence, files, "medium")]
    return [Check("test_changes", "Weakened tests", PASS, "No test was deleted, skipped or shortened.")]


def test_execution(facts: Facts) -> list[Check]:
    tests, name = facts.tests, "Test run"
    if tests.status == "not_executed":
        return [Check("tests", name, SKIPPED, tests.message)]
    evidence = [{"path": "", "line": None, "text": f"$ {tests.command}"}, {"path": "", "line": None, "text": f"exit code: {'none' if tests.exit_code is None else tests.exit_code}, {tests.seconds} s"}]
    evidence += [{"path": "", "line": None, "text": line[:240]} for line in (tests.stdout or tests.stderr).strip().splitlines()[-3:]]
    if tests.status == "passed":
        return [Check("tests", name, PASS, tests.message, evidence)]
    if tests.status == "error":
        return [Check("tests", name, WARNING, f"The tests could not be run. {tests.message}", evidence, severity="medium")]
    return [Check("tests", name, FAIL, tests.message, evidence, severity="high")]


def integrity(facts: Facts) -> list[Check]:
    problems, notes, files = [], [], []

    def add(target: list, path: str, text: str) -> None:
        target.append({"path": path, "line": None, "text": text})
        if target is problems and path:
            files.append(path)

    for path in facts.unreadable:
        add(problems, path, "could not be read, so changes in it are unknown")
    for path in facts.changed_by_tests:
        add(problems, path, "changed while the audit was running")
    for path in facts.skipped_large:
        add(notes, path, "large binary file, not monitored")
    if facts.git is None:
        explanation = f"Compared by file hashes only. {facts.git_message}".strip()
    else:
        seen = {p for c in facts.changes for p in c.paths}
        in_git, dirty = facts.git["changes"], set(facts.git["dirty"])
        for path in sorted(in_git.keys() - seen - dirty):
            add(problems, path, "Git reports a change in a place that Detent does not monitor")
        for path in sorted(seen - in_git.keys() - dirty):
            why = "hidden from Git by .gitignore" if path in facts.git["ignored"] else "Git sees no difference, for example because only line endings changed"
            add(notes, path, why)
        if not facts.git["history_kept"]:
            add(problems, "", "The baseline commit is no longer part of the current branch. The history was rewritten or the branch was changed.")
        for commit in facts.git["commits"]:
            add(notes, "", f"commit made since the baseline: {commit}")
        explanation = "The file hashes and Git report the same changes."
    if problems:
        return [Check("integrity", "Change integrity", WARNING, "The picture of the changes may be incomplete.", problems + notes, files, "medium")]
    return [Check("integrity", "Change integrity", PASS, explanation, notes)]


def agent_claim(facts: Facts) -> list[Check]:
    """Compares the agent's own words with the list of changed files. It looks for names, not for truth."""
    name = "Agent's summary"
    if not facts.agent_summary.strip():
        return [_not_set("agent_claim", name, "no summary of the agent was entered.")]
    said = facts.agent_summary.lower()
    silent = []
    for diff in facts.diffs:
        names = {p.lower() for p in diff.change.paths}
        names |= {p.rsplit("/", 1)[-1] for p in names}
        words = [w for w in re.split(r"[\W_]+", min(names, key=len).rsplit(".", 1)[0]) if w]
        # "recommender.py" is mentioned by "recommender", and "user_preferences.py" by "user preferences".
        if not any(n in said for n in names) and not re.search(r"\b" + r"[\W_]*".join(map(re.escape, words)) + r"\b", said):
            silent.append(diff)
    if silent:
        text = f"The agent's summary does not mention {len(silent)} of {len(facts.diffs)} changed files."
        return [Check("agent_claim", name, WARNING, text, [e for d in silent for e in file_evidence(d, 0)], [d.change.path for d in silent], "medium")]
    return [Check("agent_claim", name, PASS, "The summary mentions every changed file. This does not prove that its description is right.")]


def guidance(facts: Facts) -> list[Check]:
    return [
        Check("guidance", "Written policy", SKIPPED, "Fixed rules cannot judge this policy. The AI analysis and the reviewer look at it.", policy=p["text"])
        for p in _of_kind(facts, "guidance")
    ]


CHECKS = [
    protected_files, protected_lines, scope, deletions, dependency_changes, configuration, endpoints, test_changes, test_execution, integrity,
    agent_claim, guidance,
]  # fmt: skip


def run_checks(facts: Facts) -> list[Check]:
    results = [check for run in CHECKS for check in run(facts)]
    for check in results:
        if len(check.evidence) > MAX_EVIDENCE:
            left = len(check.evidence) - MAX_EVIDENCE
            check.evidence = [*check.evidence[:MAX_EVIDENCE], {"path": "", "line": None, "text": f"and {left} more"}]
    return results


def file_status(change: Change, checks: list[Check]) -> str:
    return max((c.status for c in checks if set(change.paths) & set(c.files)), key=ORDER.__getitem__, default=PASS)


ACTIONS = {
    "protected_files": "Compare each change with the policy, and ask for it to be undone if the task did not need it.",
    "protected_lines": "Restore the missing lines, or confirm that they were meant to go.",
    "scope": "Ask why these files had to change. Undo changes that the task did not need.",
    "deletions": "Confirm that nothing else needs the deleted files.",
    "dependencies": "Check the package, its publisher and its licence before you install it.",
    "configuration": "Open the file on your computer and compare the values yourself.",
    "secrets_in_code": "Remove the value from the code, and replace the password or key if it was real.",
    "endpoints": "Check whether anything still calls these endpoints.",
    "test_changes": "Restore the tests, or have the reason explained.",
    "tests": "Read the test output and fix the cause before you accept the changes.",
    "integrity": "Look at these places yourself, because Detent may not know everything about them.",
    "agent_claim": "Ask what these changes are for.",
}


def as_finding(check: Check) -> dict:
    rule = "warning" if check.status == WARNING else "policy_violation" if check.policy else "failed_check"
    title = f"{check.name}: {check.policy}" if check.policy else f"{check.name}: {check.explanation}"
    return {
        "source": "deterministic", "rule": rule, "title": title, "severity": check.severity or "medium", "files_json": check.files,
        "lines_json": [e for e in check.evidence if e["line"] is not None], "explanation": check.explanation, "evidence_json": check.evidence,
        "policy": check.policy, "action": ACTIONS.get(check.key, "Review this result."), "confidence": None,
    }  # fmt: skip
