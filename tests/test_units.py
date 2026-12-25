import os
import sys

import pytest

from backend.config import ROOT, Settings
from backend.errors import AppError
from backend.schemas.ai import AIFinding
from backend.services import ai_auditor, dependencies
from backend.services.change_detection import Change, changed_lines, compare, count, snapshot_diff
from backend.services.diff_service import DiffService, FileDiff
from backend.services.git_service import GitService
from backend.services.patterns import matches
from backend.services.risk_service import RiskRules, assess, load_rules
from backend.services.secrets import HIDDEN, has_secret, is_secret_path, redact
from backend.services.snapshot_service import FolderUnavailable, SnapshotService, is_ignored
from backend.services.test_runner import TestResult, run_tests, split_command
from backend.services.verification_engine import Facts, as_finding, run_checks

from .conftest import commit_all, git

RULES = load_rules(ROOT / "backend" / "risk_rules.json")


@pytest.fixture
def snapshots(tmp_path):
    return SnapshotService(tmp_path / "store", 2_000_000, 1000)


def write(folder, files: dict[str, str | bytes]):
    for name, content in files.items():
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content if isinstance(content, bytes) else content.encode())
    return folder


# --- Snapshots and hashes ---


def test_hash_decides_and_not_the_time_stamp(tmp_path, snapshots):
    root = write(tmp_path / "p", {"a.py": "x = 1\n"})
    before = snapshots.scan(root, [])
    os.utime(root / "a.py", (1, 1))
    assert compare(before.files, snapshots.scan(root, []).files) == []
    # Same size and same time stamp, other content: a full scan must still find it.
    info = (root / "a.py").stat()
    (root / "a.py").write_text("x = 2\n")
    os.utime(root / "a.py", ns=(info.st_atime_ns, info.st_mtime_ns))
    assert [c.type for c in compare(before.files, snapshots.scan(root, []).files)] == ["modified"]


def test_ignored_large_binary_and_secret_files(tmp_path, snapshots):
    root = write(tmp_path / "p", {
        "node_modules/x/index.js": "1", "src/__pycache__/a.pyc": b"1", "big.bin": b"\0" * 1_500_000, "small.png": b"\0abc", "src/a.py": "a",
        ".env": "PASSWORD=hunter2hunter2", "logs/today.log": "x",
    })  # fmt: skip
    scan = snapshots.scan(root, ["logs/"])
    assert {p: e["kind"] for p, e in scan.files.items()} == {"small.png": "binary", "src/a.py": "text", ".env": "secret"}
    assert scan.skipped_large == ["big.bin"]
    stored = b"".join(f.read_bytes() for f in snapshots.blobs.rglob("*") if f.is_file())
    assert b"hunter2" not in stored


def test_missing_folder_is_an_error_and_not_a_deletion(tmp_path, snapshots):
    with pytest.raises(FolderUnavailable):
        snapshots.scan(tmp_path / "gone", [])


def test_unreadable_file_keeps_its_entry(tmp_path, snapshots, monkeypatch):
    root = write(tmp_path / "p", {"a.py": "a", "b.py": "b"})
    before = snapshots.scan(root, []).files
    real = SnapshotService._read

    def locked(self, file, path, again):
        if path == "a.py":
            raise PermissionError("locked")
        return real(self, file, path, again)

    monkeypatch.setattr(SnapshotService, "_read", locked)
    scan = snapshots.scan(root, [], before)
    assert scan.unreadable == ["a.py"] and compare(before, scan.files) == []


@pytest.mark.skipif(os.name == "nt", reason="Links need extra rights on Windows")
def test_links_are_not_followed(tmp_path, snapshots):
    outside = write(tmp_path / "outside", {"private.txt": "do not read"})
    root = write(tmp_path / "p", {"a.py": "a"})
    (root / "file.txt").symlink_to(outside / "private.txt")
    (root / "folder").symlink_to(outside, target_is_directory=True)
    files = snapshots.scan(root, []).files
    assert files["file.txt"]["kind"] == files["folder"]["kind"] == "link" and "folder/private.txt" not in files


def test_compare_finds_every_type_and_similar_renames(tmp_path, snapshots):
    body = "\n".join(f"line {i}" for i in range(20))
    root = write(tmp_path / "p", {"same.py": "s", "edit.py": "1", "gone.py": "bye", "old.py": body, "moved.py": "exact content"})
    before = snapshots.scan(root, []).files
    for name in ("gone.py", "old.py", "moved.py"):
        (root / name).unlink()
    write(root, {"edit.py": "2", "fresh.py": "hello", "new.py": body.replace("line 3", "line three"), "sub/moved.py": "exact content"})
    changes = {c.path: (c.type, c.old_path) for c in compare(before, snapshots.scan(root, []).files, snapshots.text)}
    assert changes == {
        "edit.py": ("modified", None), "gone.py": ("deleted", None), "fresh.py": ("added", None), "new.py": ("renamed", "old.py"),
        "sub/moved.py": ("renamed", "moved.py"),
    }  # fmt: skip


def test_ignore_rules_and_patterns():
    assert is_ignored("a/node_modules/b/c.js", []) and not is_ignored("src/build.py", [])
    assert matches("src/Auth/login.py", ["auth/"]) and not matches("src/authors.py", ["auth/"])
    assert matches("src/a/b.py", ["src/*"]) and matches("db/x.sql", ["*.sql"]) and not matches("lib/src/a.py", ["src/a.py"])
    assert matches("src\\a.py".replace("\\", "/"), ["src\\a.py"]) and matches("x/y/z.py", ["x/**/z.py"])


# --- Diffs and Git ---


def test_line_numbers_and_counts():
    change = Change("a.py", "modified", {"sha": "1"}, {"sha": "2"})
    diff = snapshot_diff(change, "one\ntwo\nthree\n", "one\n2\nthree\n-- four\n")
    assert changed_lines(diff) == [("-", 2, "two"), ("+", 2, "2"), ("+", 4, "-- four")] and count(diff) == (2, 1)


def _session(service: GitService, root, files) -> dict:
    state = service.state(root)
    return {"git_commit": state.commit, "git_dirty": state.dirty, "baseline": files}


def test_git_diff_is_used_and_leaves_the_repository_alone(tmp_path, snapshots):
    root = write(tmp_path / "p", {"a b.py": "one\ntwo\n", "keep.py": "k"})
    commit_all(root)
    service = GitService()
    session = _session(service, root, snapshots.scan(root, []).files)
    write(root, {"a b.py": "one\n2\n", "new.py": "n\n"})
    index = (root / ".git" / "index").read_bytes()
    diffs = DiffService(snapshots, service)
    found = {c.path: diffs.file_diff(c, {"path": str(root)}, session) for c in diffs.net_changes(session, snapshots.scan(root, []).files)}
    assert found["a b.py"].source == "git" and "-two" in found["a b.py"].diff and (found["a b.py"].additions, found["a b.py"].deletions) == (1, 1)
    assert found["new.py"].source == "snapshot" and "+n" in found["new.py"].diff
    assert service.changed_since(root, session["git_commit"]) == {"a b.py": "M", "new.py": "A"}
    assert (root / ".git" / "index").read_bytes() == index


def test_work_that_was_not_committed_belongs_to_the_baseline(tmp_path, snapshots):
    root = write(tmp_path / "p", {"a.py": "one\n"})
    commit_all(root)
    write(root, {"a.py": "one\nmine\n"})
    service = GitService()
    session = _session(service, root, snapshots.scan(root, []).files)
    write(root, {"a.py": "one\nmine\nagent\n"})
    diffs = DiffService(snapshots, service)
    [change] = diffs.net_changes(session, snapshots.scan(root, []).files)
    result = diffs.file_diff(change, {"path": str(root)}, session)
    assert result.source == "snapshot" and [x[2] for x in changed_lines(result.diff)] == ["agent"]


def test_git_states(tmp_path):
    service, root = GitService(), write(tmp_path / "p", {"a.py": "1"})
    assert not service.state(root).usable
    git(root, "init", "-q")
    assert "no commit" in service.state(root).message
    commit_all(root)
    first = service.state(root).commit
    write(root, {"a.py": "2"})
    commit_all(root)
    kept, commits = service.commits_since(root, first)
    assert kept and len(commits) == 1


# --- Secrets ---


def test_secret_files_and_values():
    assert all(is_secret_path(p) for p in (".env", "config/.env.local", "keys/server.pem", ".aws/config", "secrets.yaml", "id_rsa"))
    assert not any(is_secret_path(p) for p in (".env.example", "src/keyboard.py", "environment.py"))
    text = redact('+API_KEY = "abcd1234efgh"\n+url = "postgres://bob:hunter22@db/x"\n+x = "ghp_abcdefghijklmnopqrstuvwxyz"\n+PASSWORD=supersecret\n+' + "A" * 64)
    assert not any(s in text for s in ("abcd1234", "hunter22", "ghp_", "supersecret", "AAAA")) and text.count(HIDDEN) == 5
    assert has_secret('password = "Tr0ub4dor3"') and not has_secret('password = "your_password"') and not has_secret("token = get_token()")


# --- Checks ---


def facts(files: dict[str, tuple[str | None, str | None]], policies=(), **more) -> Facts:
    diffs = []
    for path, (before, after) in files.items():
        kind = "added" if before is None else "deleted" if after is None else "modified"
        entries = [{"sha": str(hash(t)), "kind": "text", "size": 1} if t is not None else None for t in (before, after)]
        change = Change(path, kind, *entries)
        diff = snapshot_diff(change, before, after)
        diffs.append(FileDiff(change, redact(diff), "none" if is_secret_path(path) else "snapshot", "", *count(diff)))
    policies = [{"patterns": [], "terms": [], "severity": "high", "text": p["kind"], **p} for p in policies]
    return Facts(diffs, policies, dict(files), **{"tests": TestResult("pytest", "passed", 0), **more})


def results(f: Facts) -> dict[str, list]:
    out: dict[str, list] = {}
    for c in run_checks(f):
        out.setdefault(c.key, []).append(c)
    return out


def test_protected_and_scope():
    policies = [{"kind": "protected_files", "patterns": ["auth/"]}, {"kind": "allowed_scope", "patterns": ["src/"]}]
    r = results(facts({"src/auth/login.py": ("a", "b"), "docs/x.md": (None, "x")}, policies))
    assert r["protected_files"][0].status == "FAIL" and r["protected_files"][0].files == ["src/auth/login.py"]
    assert r["scope"][0].status == "FAIL" and r["scope"][0].files == ["docs/x.md"]
    r = results(facts({"src/a.py": ("a", "b")}, policies))
    assert r["protected_files"][0].status == r["scope"][0].status == "PASS"


def test_a_check_without_a_policy_is_not_called_passed():
    r = results(facts({"a.py": ("a", "b")}))
    assert r["protected_files"][0].status == r["scope"][0].status == r["agent_claim"][0].status == "SKIPPED"


def test_moving_a_protected_file_away_is_noticed():
    f = facts({"b.py": ("x", "x")}, [{"kind": "protected_files", "patterns": ["a.py"]}, {"kind": "no_delete"}])
    f.diffs[0].change.type, f.diffs[0].change.old_path = "renamed", "a.py"
    r = results(f)
    assert r["protected_files"][0].status == "FAIL" and r["deletions"][0].status == "FAIL"


def test_protected_lines_may_move_but_not_change():
    policy = [{"kind": "protected_lines", "patterns": ["opts.py"], "terms": ["enabled"]}]
    before = 'a = {"enabled": True}\nb = {"enabled": True}\nother = 1\n'
    assert results(facts({"opts.py": (before, 'new\nb = {"enabled": True}\n  a = {"enabled": True}\n')}, policy))["protected_lines"][0].status == "PASS"
    c = results(facts({"opts.py": (before, before.replace('b = {"enabled": True}', 'b = {"enabled": False}'))}, policy))["protected_lines"][0]
    assert c.status == "FAIL" and [(e["line"], e["text"]) for e in c.evidence] == [(2, '- b = {"enabled": True}')]


def test_dependencies():
    old, new = "fastapi==1.0\n# x\n", "FastAPI==1.1\nleft_pad>=2 ; python_version > '3'\n"
    c = results(facts({"requirements.txt": (old, new)}))["dependencies"][0]
    assert c.status == "WARNING" and [e["text"] for e in c.evidence] == ["new: left-pad >=2", "changed: fastapi ==1.0 to ==1.1"]
    assert results(facts({"requirements.txt": (old, new)}, [{"kind": "no_new_dependencies"}]))["dependencies"][0].status == "FAIL"
    assert dependencies.parse("package.json", '{"dependencies": {"a": "1"}, "devDependencies": {"b": "2"}}') == {"a": "1", "b": "2"}
    assert dependencies.parse("pyproject.toml", '[project]\ndependencies = ["httpx[http2]>=0.2"]') == {"httpx": ">=0.2"}
    assert dependencies.parse("package.json", "{broken") is None


def test_configuration_never_shows_values():
    r = results(facts({".env": ("KEY=oldvalue123", "KEY=newvalue456"), "a.py": ("", 'password = "Tr0ub4dor3"\n')}))
    assert r["configuration"][0].status == "WARNING" and r["secrets_in_code"][0].status == "FAIL"
    everything = str([c.dict() for cs in r.values() for c in cs] + [as_finding(cs[0]) for cs in r.values()])
    assert "value123" not in everything and "value456" not in everything and "Tr0ub4dor3" not in everything


def test_endpoints_and_weakened_tests():
    old = '@app.get("/a")\ndef a(): ...\n@app.post("/b")\ndef b(): ...\n'
    c = results(facts({"api.py": (old, '@app.get("/a")\n')}, [{"kind": "keep_endpoints"}]))["endpoints"][0]
    assert c.status == "FAIL" and c.evidence[0]["line"] == 3
    c = results(facts({"tests/test_a.py": ("def test_a():\n  assert 1\ndef test_b():\n  assert 2\n", "import pytest\n@pytest.mark.skip\ndef test_a():\n  assert 1\n")}))
    assert c["test_changes"][0].status == "WARNING" and len(c["test_changes"][0].evidence) == 3


def test_agent_summary_is_compared_with_the_files():
    files = {"app/recommender.py": ("a", "b"), "app/user_preferences.py": ("a", "b")}
    c = results(facts(files, agent_summary="Fixed a bug in the recommender."))["agent_claim"][0]
    assert c.status == "WARNING" and c.files == ["app/user_preferences.py"]
    assert results(facts(files, agent_summary="Changed recommender.py and the user preferences."))["agent_claim"][0].status == "PASS"


def test_integrity_uses_git_as_second_witness():
    good = {"changes": {"a.py": "M"}, "dirty": [], "ignored": set(), "commits": [], "history_kept": True}
    files = {"a.py": ("a", "b")}
    assert results(facts(files, git=good))["integrity"][0].status == "PASS"
    c = results(facts(files, git={**good, "changes": {"a.py": "M", "dist/x.js": "M"}}))["integrity"][0]
    assert c.status == "WARNING" and c.files == ["dist/x.js"]
    assert results(facts(files, git={**good, "history_kept": False}))["integrity"][0].status == "WARNING"
    assert results(facts(files, unreadable=["b.py"]))["integrity"][0].status == "WARNING"


# --- Tests of the monitored project ---


def test_test_runner(tmp_path):
    write(tmp_path, {"ok.py": "import os; print('fine', os.environ.get('OMNIROUTE_API_KEY'))", "bad.py": "import sys; print('no', file=sys.stderr); sys.exit(3)", "slow.py": "import time; time.sleep(60)"})
    ok = run_tests("python ok.py", tmp_path, 20)
    assert (ok.status, ok.exit_code, ok.stdout.strip()) == ("passed", 0, "fine None")
    bad = run_tests("python bad.py", tmp_path, 20)
    assert (bad.status, bad.exit_code, bad.stderr.strip()) == ("failed", 3, "no")
    assert run_tests("python slow.py", tmp_path, 1).status == "timed_out"
    assert run_tests("", tmp_path, 1).status == "not_executed" and run_tests("no-such-program-x", tmp_path, 1).status == "error"


def test_test_command_has_no_shell():
    assert split_command('pytest -k "a and b"') == ["pytest", "-k", "a and b"]
    for command in ("pytest && del x", "pytest; ls", "a | b", "a > b", '"open'):
        with pytest.raises(AppError):
            split_command(command)


def test_gateway_key_does_not_reach_the_tests(tmp_path, monkeypatch):
    monkeypatch.setenv("OMNIROUTE_API_KEY", "secret-gateway-key")
    write(tmp_path, {"a.py": "import os; print(os.environ.get('OMNIROUTE_API_KEY'))"})
    assert run_tests(f'"{sys.executable}" a.py', tmp_path, 20).stdout.strip() == "None"


# --- Risk ---


def finding(number=1, **values) -> dict:
    return {"id": number, "source": "deterministic", "rule": "policy_violation", "title": "t", "severity": "high", "confidence": None, "accepted": 0, **values}


def test_score_is_a_sum_that_can_be_checked():
    ai = finding(2, source="ai", rule="ai_finding", confidence="medium")
    risk = assess([finding(), ai], "passed", "done", True, RULES)
    assert [p["points"] for p in risk["parts"]] == [45, 14] and risk["score"] == 59 and risk["level"] == "high"


def test_clear_needs_tests_and_ai():
    assert assess([], "passed", "done", True, RULES)["level"] == "clear"
    assert assess([], "not_executed", "done", True, RULES)["level"] == "low"
    assert assess([], "passed", "unavailable", True, RULES)["level"] == "low"
    assert assess([finding(rule="failed_check")], "failed", "done", True, RULES)["level"] == "medium"
    assert assess([finding(severity="critical")], "passed", "done", True, RULES)["level"] == "critical"


def test_ai_points_are_limited_and_accepted_risks_stay_visible():
    many = [finding(i, source="ai", rule="ai_finding", severity="critical", confidence="high") for i in range(9)]
    assert assess(many, "passed", "done", True, RULES)["score"] == RULES.ai_total_limit
    risk = assess([finding(accepted=1)], "passed", "done", True, RULES)
    assert (risk["score"], risk["open_score"], risk["open_level"]) == (45, 0, "clear")


def test_wrong_rules_are_refused():
    values = RULES.model_dump()
    values["levels"]["low"] = 90
    with pytest.raises(ValueError):
        RiskRules(**values)


# --- Evidence of the AI ---

DIFF = '--- a/p.py\n+++ b/p.py\n@@ -1,3 +1,3 @@\n import x\n-OPTION = {"enabled": True}\n+OPTION = {"enabled": False}\n end'


def ai_finding(**values) -> AIFinding:
    return AIFinding(**{"title": "Option off", "severity": "HIGH", "affected_files": ["p.py"], "evidence": ['+OPTION = {"enabled": False}'], "explanation": "It is off.",
                        "related_policy": 1, "recommended_action": "Undo", "confidence": "High", **values})  # fmt: skip


def test_ai_evidence_must_exist():
    kept, _ = ai_auditor.verify(ai_finding(), {"p.py": DIFF}, [{"text": "Keep options"}])
    assert kept["lines_json"] == [{"path": "p.py", "line": 2, "text": '+ OPTION = {"enabled": False}'}]
    assert kept["severity"] == "high" and kept["policy"] == "Keep options"
    for wrong in ({"evidence": ["- login()"]}, {"evidence": ["import x"]}, {"evidence": []}, {"affected_files": ["other.py"]}, {"evidence": ["+"]}):
        assert ai_auditor.verify(ai_finding(**wrong), {"p.py": DIFF}, [])[0] is None
    assert ai_auditor.verify(ai_finding(related_policy=7), {"p.py": DIFF}, [])[0]["policy"] is None


def test_payload_keeps_secrets_out_and_long_diffs_short():
    settings = Settings(_env_file=None, ai_max_file_chars=300, ai_max_total_chars=2000)
    base = {"old_path": None, "type": "modified", "note": "", "status": "PASS"}
    files = [{**base, "path": ".env", "diff": "+KEY=leaked"}, {**base, "path": "a.py", "diff": DIFF}, {**base, "path": "z.py", "diff": "@@ -0,0 +1,99 @@\n" + "+line of code\n" * 99}]
    payload = ai_auditor.build_payload({"task": 'use password = "hunter2222"', "policies": [], "agent_summary": ""}, files, [], settings)
    assert "leaked" not in payload.text and "hunter2222" not in payload.text and "[the rest of this diff was cut off]" in payload.text
    assert set(payload.sent) == {"a.py", "z.py"} and {x["path"] for x in payload.left_out} == {".env", "z.py"}
