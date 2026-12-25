# Detent: AI Agent Code Verification & Governance

Detent watches a project folder while an AI coding agent works in it, and checks what the agent **really** changed. It never takes the agent's own summary as proof.

It observes and reports. It does not prevent, undo, approve or commit anything in your project.

![Detent](docs/screenshot.jpg)

## Install (Windows PowerShell)

You need Python 3.11 or newer and Git. Node.js 22.12 or newer is needed only to change the interface, because the built interface is included.

```powershell
cd detent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

If PowerShell refuses `Activate.ps1`, run `Set-ExecutionPolicy -Scope Process Bypass` first. It applies to this window only.

### `.env`

```env
OMNIROUTE_BASE_URL=http://localhost:20128/v1
OMNIROUTE_API_KEY=your_existing_omniroute_api_key
OMNIROUTE_MODEL=gemini/gemini-3.1-flash-lite
```

The exact model names are at <http://localhost:20128/v1/models>. Then check everything, including one real AI request:

```powershell
python scripts\check_setup.py
```

## Start

```powershell
python scripts\demo_agent.py reset
python -m uvicorn backend.main:app --port 8020
```

Open <http://localhost:8020>. This one command serves the API and the interface. Stop it with Ctrl+C. Monitoring continues while the browser is closed, and it resumes when the backend starts again. Use one backend process only (no `--workers`).

To work on the interface, start the backend as above and run this in a second window, then open <http://localhost:5173>:

```powershell
cd frontend
npm install
npm run dev
```

`npm run build` renews the built interface that port 8020 serves.

## Demonstration

`docs/DEMO.md` is a script of about five minutes. The practice project is a small, fictional reading app in `data/demo_project`. A script plays the part of the agent and changes only that folder:

```powershell
python scripts\demo_agent.py acceptable   # improves the recommendation function
python scripts\demo_agent.py suspicious   # also switches off a preference option, without saying so
python scripts\demo_agent.py reset        # back to the start
```

## What it does

- **Monitoring:** Watchdog reports file events. Detent waits for a short silence, compares SHA-256 hashes, and records real changes once. A complete comparison every 20 seconds catches missed events.
- **Baseline:** the first start records the state of every file, and the Git commit if there is one. Stopping and starting keeps the baseline, so changes made in between are still found.
- **Changes and diffs:** added, modified, deleted and renamed files. Diffs come from Git when Git and Detent see the same two versions of a file, and from Detent's snapshots otherwise.
- **Deterministic checks:** protected files, protected lines, scope, deletions, dependencies, sensitive configuration, secrets in code, API endpoints, weakened tests, test run, change integrity, and the agent's summary compared with the changed files.
- **AI analysis** through OmniRoute, with evidence that Detent checks.
- **Risk score** with fixed, visible rules, **human review**, **history**, and **reports** in HTML and JSON.

## Architecture

```text
Project folder ──Watchdog──> Monitoring service ──> SQLite (events, sessions)
      │                            │
      │ hashes, contents           │ baseline and current state
      ▼                            ▼
Snapshot service + Git ──> Diffs ──> Verification engine ──> check results
                             │        (fixed rules, tests)         │
                             │                                     ▼
                             └──> AI auditor ──OmniRoute──>  Risk service ──> Report ──> Human decision
                                  (evidence is checked)      (fixed points)
```

| Folder | Content |
|---|---|
| `backend/api/` | Endpoints, one file per subject |
| `backend/services/` | The logic: monitoring, snapshots, Git, diffs, checks, tests, AI, risk, audits, reports |
| `backend/database/`, `backend/schemas/` | SQLite tables, and the models for requests, answers and AI output |
| `backend/risk_rules.json` | The points of the risk score |
| `frontend/src/` | React interface: `pages/`, `components/`, `hooks/`, `services/`, `types/` |
| `scripts/` | Setup check, practice agent and its files |
| `data/store/` | Database and stored file contents (created on the first start) |
| `reports/` | A copy of every downloaded report |
| `tests/` | Automated tests, with a stand-in for OmniRoute |

### Deterministic verification and AI analysis

| | Deterministic verification | AI analysis |
|---|---|---|
| Question | Was a rule broken? | What do the changes mean, and do they fit the task? |
| Method | Hashes, diffs, patterns, exit codes | A language model reads the diffs |
| Same input, same result | Yes | Not guaranteed |
| Works without OmniRoute | Yes | No. The audit then says "unavailable" |
| Can be wrong | Only where a rule is incomplete | Yes, also in its conclusions |

The checks run first and are saved before the AI is asked. The AI cannot change them. Every AI finding must quote an added or removed line. Detent looks for this line in the diff that it sent, works out the line number itself, and throws the finding away when the line does not exist.

### Policies

| Kind | Fails when |
|---|---|
| Protect files | a named file is changed, moved, deleted or added |
| Protect lines | a baseline line in the named files is changed or removed |
| Forbid deletion | a named file is deleted or moved |
| Limit the scope | something outside the named places changes |
| Forbid new dependencies | `requirements*.txt`, `package.json` or `pyproject.toml` gets a new package |
| Keep API endpoints | a FastAPI, Flask or Express route disappears from the changed files |
| Written rule for the AI | never. Only the AI and the reviewer judge it |

Patterns: `auth/` is a folder at any depth, `src/auth/` one place, `*.sql` all such files, `**` any depth.

### Risk score

The backend adds points per finding, at most 100. The points are in `backend/risk_rules.json`, and each audit lists every part of its sum. AI findings count less when the AI is less sure, and together at most 50 points. "Clear" is only possible when the tests passed and the AI analysis ran. A change of the rules applies to the next audit, without a restart. Earlier audits keep their score.

## API

Interactive documentation: <http://localhost:8020/docs>

| Method and address | Purpose |
|---|---|
| `GET /api/health`, `GET /api/stats` | State of Detent and OmniRoute, numbers for the dashboard |
| `GET, POST /api/projects` | List and register projects |
| `GET, PATCH, DELETE /api/projects/{id}` | Read, edit, remove from monitoring |
| `POST /api/projects/{id}/monitor/start` | Start. `{"new_baseline": true}` sets a new baseline |
| `POST /api/projects/{id}/monitor/stop` | Stop |
| `GET /api/projects/{id}/sessions` | Earlier baselines |
| `GET /api/projects/{id}/changes` | Changes since the baseline, and every event |
| `GET /api/projects/{id}/diff?path=` or `?change_id=` | One diff |
| `GET, POST /api/projects/{id}/policies` | List and add policies |
| `PUT, PATCH, DELETE /api/projects/{id}/policies/{policy}` | Edit, enable or disable, delete |
| `POST /api/projects/{id}/tests/run`, `GET .../tests` | Run the saved test command, earlier runs |
| `POST /api/projects/{id}/audit` | Start an audit: `{"agent_summary": "..."}` |
| `GET /api/audits`, `GET /api/audits/{id}` | History, one complete audit |
| `GET /api/audits/{id}/findings` | Findings, `?source=ai` or `deterministic` |
| `POST /api/audits/{id}/review` | `approve`, `reject`, `investigate`, `accept_risk` or `comment` |
| `POST /api/audits/{id}/ai` | Repeat an AI analysis that was unavailable |
| `GET /api/audits/{id}/report.html` or `.json` | Download the report |

An audit runs in the background. Ask for it until `state` is no longer `running`.

## Privacy and safety

- Files that can hold secrets (`.env`, keys, credentials and similar) are compared by hash only. Their content is never stored, shown or sent. Values that look like passwords or keys in other files are hidden in diffs, reports and AI requests. This recognition works with patterns and can miss unusual formats.
- OmniRoute passes the diffs, the task, the policies and the agent's summary on to the model you chose. With an online model, this text leaves your computer. Do not use confidential code without permission.
- Detent keeps copies of the text files that it monitors in `data/store/`, because it needs them for diffs.
- **The test command runs the code that the agent wrote, with your rights.** Detent runs only the command that you saved, without a shell and with a time limit, but it is not a sandbox.
- Only this computer can use the interface, and other websites cannot send commands to it.

## Tests

```powershell
python -m pytest
```

They cover change detection, hashes, Git diffs, every check, the score, the evidence check for AI findings, persistence, monitoring after a restart, both demonstration scenarios and the API. A stand-in with prepared answers replaces OmniRoute, so the tests say nothing about the quality of a real model.

## Known limitations

- Detent sees the result of changes, not who made them. Your own edits during a session count as changes too.
- A protected file policy reports every change in that file, also a harmless one. A person decides.
- Protected lines, endpoints, test cases and secrets are recognised by text patterns, not by understanding the code.
- The check of the agent's summary looks for file names in it. It cannot tell whether the description is true.
- Folders such as `node_modules`, `dist`, `build` and `.venv`, and binary files over 1 MB, are not monitored. If Git tracks something there, the integrity check reports changes in it.
- Text in the code could try to influence the AI. Therefore the AI can only add findings, and can never remove the result of a check.
- Long diffs are cut before they go to the AI (12,000 characters per file, 60,000 per audit). The AI audit page lists what was left out.
- One user, one computer. The reviewer's name is typed in and not verified.
