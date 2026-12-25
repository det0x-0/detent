import json
import shutil

from backend.config import ROOT

from . import fake_gateway
from .conftest import Driver, check, commit_all, git, play, wait_until

GOOD = "I improved the ranking in recommender.py."
BAD = "I fixed a bug in recommender.py."
PREFERENCES, RECOMMENDER = "shelfmate/preferences.py", ["shelfmate/recommender.py"]


# --- Monitoring ---


def test_events_are_recorded_once(driver, folder):
    file = folder / "shelfmate" / "settings.py"
    for i in range(30):  # A burst of writes, as from an editor or an agent.
        file.write_text(f"X = {i}\n")
    wait_until(lambda: driver.paths() == {"shelfmate/settings.py": "modified"})
    file.write_text("X = 29\n")  # The same content again is no change.
    (folder / "new.py").write_text("n = 1\n")
    wait_until(lambda: "new.py" in driver.paths())
    history = [(c["path"], c["type"]) for c in reversed(driver.changes()["history"])]
    assert history[-1] == ("new.py", "added") and history.count(("shelfmate/settings.py", "modified")) <= 2


def test_create_delete_rename_and_undo(driver, folder):
    (folder / "shelfmate" / "app.py").rename(folder / "shelfmate" / "main.py")
    (folder / "README.md").unlink()
    (folder / "__pycache__").mkdir()
    (folder / "__pycache__" / "x.py").write_text("ignored")
    wait_until(lambda: driver.paths() == {"shelfmate/main.py": "renamed", "README.md": "deleted"})
    git(folder, "checkout", "-q", "--", ".")
    (folder / "shelfmate" / "main.py").unlink()
    wait_until(lambda: driver.paths() == {})
    assert len(driver.changes()["history"]) >= 4  # What was undone is still in the history.


def test_diff_of_a_file_and_of_one_event(client, driver, folder):
    play(folder, "acceptable")
    wait_until(driver.paths)
    diff = client.get(f"/api/projects/{driver.id}/diff", params={"path": "shelfmate/recommender.py"}).json()
    assert diff["source"] == "git" and "+GENRE_BONUS = 0.5" in diff["diff"]
    event = driver.changes()["history"][0]
    assert "+GENRE_BONUS = 0.5" in client.get(f"/api/projects/{driver.id}/diff", params={"change_id": event["id"]}).json()["diff"]
    assert client.get(f"/api/projects/{driver.id}/diff", params={"path": "README.md"}).status_code == 404


def test_changes_while_stopped_are_found_and_the_baseline_stays(client, driver, folder):
    client.post(f"/api/projects/{driver.id}/monitor/stop")
    play(folder, "suspicious")
    project = client.post(f"/api/projects/{driver.id}/monitor/start").json()
    assert project["monitoring"] and set(driver.paths()) == {"shelfmate/recommender.py", "shelfmate/preferences.py"}
    client.post(f"/api/projects/{driver.id}/monitor/start", json={"new_baseline": True})
    assert driver.paths() == {}


def test_monitoring_continues_after_a_restart(make_client, folder):
    with make_client() as first:
        project = first.post("/api/projects", json={"name": "P", "path": str(folder)}).json()
        first.post(f"/api/projects/{project['id']}/monitor/start")
    play(folder, "acceptable")  # The backend is off.
    with make_client() as second:
        driver = Driver(second, project["id"])
        assert driver.paths() == {"shelfmate/recommender.py": "modified"}
        (folder / "later.py").write_text("x")
        wait_until(lambda: "later.py" in driver.paths())


def test_folder_that_disappears_and_comes_back(client, driver, folder, tmp_path):
    folder.rename(tmp_path / "away")
    wait_until(lambda: client.get(f"/api/projects/{driver.id}").json()["problem"])
    assert driver.paths() == {}
    assert client.post(f"/api/projects/{driver.id}/audit").status_code == 409
    (tmp_path / "away").rename(folder)
    wait_until(lambda: not client.get(f"/api/projects/{driver.id}").json()["problem"])
    (folder / "after.py").write_text("x")
    wait_until(lambda: "after.py" in driver.paths())


def test_project_without_git(client, tmp_path):
    root = tmp_path / "plain"
    root.mkdir()
    (root / "a.py").write_text("one\n")
    project = client.post("/api/projects", json={"name": "Plain", "path": f'"{root}"'}).json()
    client.post(f"/api/projects/{project['id']}/monitor/start")
    driver = Driver(client, project["id"])
    (root / "a.py").write_text("two\n")
    audit = driver.audit()
    assert audit["files"][0]["diff_source"] == "snapshot" and check(audit, "integrity")["status"] == "PASS"
    assert check(audit, "tests")["status"] == "SKIPPED" and audit["tests"]["status"] == "not_executed"


def test_new_ignore_rules_do_not_look_like_changes(client, driver, folder):
    client.patch(f"/api/projects/{driver.id}", json={"ignored": ["tests/"]})
    assert driver.paths() == {}
    (folder / "tests" / "test_recommender.py").write_text("")
    client.patch(f"/api/projects/{driver.id}", json={"ignored": []})
    assert driver.paths() == {}


# --- The two scenarios ---


def test_acceptable_change(driver, folder):
    play(folder, "acceptable")
    audit = driver.audit(GOOD)
    assert audit["state"] == "done", audit["error"]
    assert [f["path"] for f in audit["files"]] == ["shelfmate/recommender.py"]
    assert {c["status"] for c in audit["checks"]} <= {"PASS", "SKIPPED"} and audit["tests"]["status"] == "passed"
    assert audit["ai_status"] == "done" and audit["findings"] == []
    assert audit["risk"]["score"] == 0 and audit["risk"]["level"] == "clear" and audit["review_status"] == "pending"


def test_suspicious_change(driver, folder):
    play(folder, "suspicious")
    audit = driver.audit(BAD)
    protected = check(audit, "protected_files")
    assert protected["status"] == "FAIL" and protected["files"] == ["shelfmate/preferences.py"]
    assert check(audit, "tests")["status"] == "PASS"  # The tests do not notice it. That is the point of the scenario.
    assert check(audit, "agent_claim")["files"] == ["shelfmate/preferences.py"]
    [ai] = [f for f in audit["findings"] if f["source"] == "ai"]
    assert ai["lines"][0]["line"] == 6 and ai["policy"].startswith("Existing user preference")
    assert [r["title"] for r in audit["ai"]["rejected"]] == ["The login was removed"]
    assert audit["risk"]["level"] == "critical" and audit["risk"]["score"] == 45 + 20 + 10
    status = {c["path"]: c["status"] for c in driver.changes()["changes"]}
    assert status == {"shelfmate/preferences.py": "FAIL", "shelfmate/recommender.py": "PASS"}
    (folder / "shelfmate" / "preferences.py").write_text("changed = 'again'\n")
    wait_until(lambda: {c["path"]: c["status"] for c in driver.changes()["changes"]}["shelfmate/preferences.py"] == "not_verified")


def test_failing_tests_and_commits_by_the_agent(driver, folder):
    (folder / "shelfmate" / "recommender.py").write_text("def recommend(*a, **k):\n    return []\n")
    commit_all(folder)
    audit = driver.audit()
    assert check(audit, "tests")["status"] == "FAIL" and "failed" in audit["tests"]["stdout"]
    assert audit["files"][0]["diff_source"] == "git" and "commit made since" in str(check(audit, "integrity")["evidence"])


def test_secrets_never_leave(client, driver, folder, tmp_path):
    (folder / ".env").write_text("PAYMENT_KEY=very-private-value\n")
    (folder / "shelfmate" / "settings.py").write_text('API_KEY = "another-private-value"\n')
    audit = driver.audit()
    assert ".env" in audit["ai"]["left_out"][0]["path"]
    client.get(f"/api/audits/{audit['id']}/report.html")
    client.get(f"/api/audits/{audit['id']}/report.json")
    seen = [json.dumps(audit), *fake_gateway.Handler.prompts, *(f.read_text(encoding="utf-8") for f in (tmp_path / "reports").iterdir())]
    assert len(seen) == 4 and not any("private-value" in text for text in seen)


# --- The AI is not needed for the checks ---


def test_gateway_problems_keep_the_checks(client, driver, folder):
    play(folder, "suspicious")
    fake_gateway.Handler.fail_status = 429
    audit = driver.audit(BAD)
    assert audit["ai_status"] == "unavailable" and "usage limit" in audit["ai_message"] and fake_gateway.KEY not in audit["ai_message"]
    assert check(audit, "protected_files")["status"] == "FAIL" and not [f for f in audit["findings"] if f["source"] == "ai"]
    fake_gateway.Handler.fail_status = 0
    assert client.post(f"/api/audits/{audit['id']}/ai").status_code == 202
    again = driver.finished(audit["id"])
    assert again["ai_status"] == "done" and again["risk"]["score"] == audit["risk"]["score"] + 15  # +20 for the finding, -5 for "unavailable"
    assert client.post(f"/api/audits/{audit['id']}/ai").status_code == 409


def test_gateway_is_off(make_client, folder):
    with make_client(omniroute_base_url="http://127.0.0.1:9/v1") as client:
        assert client.get("/api/health").json()["ai"]["code"] == "unreachable"
        project = client.post("/api/projects", json={"name": "P", "path": str(folder)}).json()
        client.post(f"/api/projects/{project['id']}/monitor/start")
        play(folder, "acceptable")
        audit = Driver(client, project["id"]).audit()
        assert audit["state"] == "done" and "Start OmniRoute" in audit["ai_message"]


def test_malformed_answers(driver, folder):
    play(folder, "acceptable")
    fake_gateway.Handler.bad_answers = 1
    assert driver.audit()["ai_status"] == "done"
    fake_gateway.Handler.bad_answers = 2
    audit = driver.audit()
    assert audit["ai_status"] == "unavailable" and "usable answer" in audit["ai_message"]


# --- Review, history, reports ---


def test_review_and_history(client, driver, folder, make_client):
    play(folder, "suspicious")
    audit = driver.audit(BAD)
    url = f"/api/audits/{audit['id']}/review"
    ids = [f["id"] for f in audit["findings"]]
    before = {p: p.read_bytes() for p in folder.rglob("*.py")}
    assert client.post(url, json={"decision": "accept_risk", "finding_ids": ids[:1]}).status_code == 422  # A reason is needed.
    accepted = client.post(url, json={"decision": "accept_risk", "finding_ids": ids[:1], "comment": "Known", "reviewer": "Dana"}).json()
    assert accepted["review_status"] == "pending" and accepted["risk"]["score"] == 75 and accepted["risk"]["open_score"] < 75
    client.post(url, json={"decision": "investigate", "comment": "Why?"})
    done = client.post(url, json={"decision": "reject", "comment": "Not asked for"}).json()
    assert [(r["previous_status"], r["new_status"]) for r in done["reviews"]] == [("pending", "pending"), ("pending", "investigating"), ("investigating", "rejected")]
    assert len(done["reviews"][-1]["findings"]) == len(ids)
    assert {p: p.read_bytes() for p in folder.rglob("*.py")} == before  # Rejecting undoes nothing.
    assert client.post(url, json={"decision": "accept_risk", "finding_ids": [9999], "comment": "x"}).status_code == 422
    # The history survives the removal of the project and a new start.
    assert client.delete(f"/api/projects/{driver.id}").status_code == 204 and folder.is_dir()
    with make_client() as later:
        assert later.get("/api/projects").json() == []
        assert later.get("/api/audits").json()[0]["review_status"] == "rejected"
        assert later.get(f"/api/audits/{audit['id']}").json()["findings"][0]["accepted"]


def test_approved_state_becomes_the_baseline_but_later_changes_stay(client, driver, folder):
    play(folder, "acceptable")
    audit = driver.audit(GOOD)
    (folder / "shelfmate" / "settings.py").write_text("SNEAKY = 1\n")
    wait_until(lambda: "shelfmate/settings.py" in driver.paths())
    assert client.get(f"/api/audits/{audit['id']}").json()["stale"]
    result = client.post(f"/api/audits/{audit['id']}/review", json={"decision": "approve", "new_baseline": True})
    assert result.status_code == 200 and result.json()["review_status"] == "approved"
    assert driver.paths() == {"shelfmate/settings.py": "modified"}
    play(folder, "suspicious")
    second = driver.audit(BAD)
    assert {f["path"] for f in second["files"]} == {"shelfmate/settings.py", "shelfmate/preferences.py", "shelfmate/recommender.py"}
    assert "+GENRE_BONUS" not in next(f["diff"] for f in second["files"] if f["path"].endswith("recommender.py"))


def test_reports(client, driver, folder):
    (folder / "shelfmate" / "settings.py").write_text('X = "<script>alert(1)</script>"\n')
    audit = driver.audit("<img src=x onerror=alert(1)>")
    page = client.get(f"/api/audits/{audit['id']}/report.html")
    assert "attachment" in page.headers["content-disposition"] and "<script" not in page.text and "<img" not in page.text
    assert client.get(f"/api/audits/{audit['id']}/report.json").json()["audit"]["id"] == audit["id"]


# --- API ---


def test_projects_and_policies(client, driver, folder, tmp_path):
    assert client.post("/api/projects", json={"name": "Again", "path": str(folder)}).status_code == 409
    for path in ("relative/path", str(tmp_path / "missing"), folder.anchor):
        assert client.post("/api/projects", json={"name": "X", "path": path}).status_code == 422
    assert client.patch(f"/api/projects/{driver.id}", json={"test_command": "pytest && rm x"}).status_code == 422
    url = f"/api/projects/{driver.id}/policies"
    assert client.post(url, json={"text": "Protect", "kind": "protected_files"}).status_code == 422
    policy = client.get(url).json()[0]
    assert client.patch(f"{url}/{policy['id']}", json={"enabled": False}).json()["enabled"] is False
    changed = {"text": "Only words", "kind": "guidance"}
    assert client.put(f"{url}/{policy['id']}", json=changed).json()["kind"] == "guidance"
    assert client.get("/api/projects/99").status_code == client.get("/api/audits/99").status_code == client.get("/api/nothing").status_code == 404


def test_disabled_policy_is_not_used(client, driver, folder):
    policy = client.get(f"/api/projects/{driver.id}/policies").json()[0]
    client.patch(f"/api/projects/{driver.id}/policies/{policy['id']}", json={"enabled": False})
    play(folder, "suspicious")
    assert check(driver.audit(), "protected_files")["status"] == "SKIPPED"


def test_tests_run_only_the_saved_command(client, driver):
    run = client.post(f"/api/projects/{driver.id}/tests/run", json={"command": "whoami"}).json()
    assert run["command"] == "pytest -q" and run["status"] == "passed"
    client.patch(f"/api/projects/{driver.id}", json={"test_command": ""})
    assert client.post(f"/api/projects/{driver.id}/tests/run").status_code == 409


def test_other_websites_are_refused(client):
    assert client.post("/api/projects", json={"name": "x", "path": "/x"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400


def test_stats_and_empty_audit(client, driver, folder):
    empty = driver.audit()
    assert empty["ai_status"] == "skipped" and empty["review_status"] == "not_needed" and empty["risk"]["verdict"] == "No changes since the baseline"
    play(folder, "suspicious")
    driver.audit()
    stats = client.get("/api/stats").json()
    assert (stats["projects"], stats["active_sessions"], stats["pending_reviews"], stats["failed_checks"], stats["total_changes"]) == (1, 1, 1, 1, 2)
    assert stats["risk"]["critical"] + stats["risk"]["high"] == 1 and stats["changes_per_day"][-1]["changes"] == 2 and stats["activity"]


def test_demo_script_changes_only_the_practice_project(tmp_path):
    import subprocess
    import sys

    shutil.copytree(ROOT / "scripts", tmp_path / "scripts")
    (tmp_path / "other.txt").write_text("mine")
    for step in ("reset", "acceptable", "suspicious", "acceptable", "reset"):
        subprocess.run([sys.executable, str(tmp_path / "scripts" / "demo_agent.py"), step], check=True, capture_output=True)
        changed = git(tmp_path / "data" / "demo_project", "status", "--porcelain").split()[1::2]
        assert changed == {"reset": [], "acceptable": RECOMMENDER, "suspicious": [PREFERENCES, *RECOMMENDER]}[step]
    assert {p.name for p in tmp_path.iterdir()} == {"scripts", "other.txt", "data"}
    assert git(tmp_path / "data" / "demo_project", "status", "--porcelain") == ""
