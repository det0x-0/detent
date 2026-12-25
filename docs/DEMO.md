# Demonstration script (about five minutes)

## Before you start

```powershell
.\.venv\Scripts\Activate.ps1
python scripts\check_setup.py
python scripts\demo_agent.py reset
python -m uvicorn backend.main:app --port 8020
```

Open <http://localhost:8020> and a second PowerShell window in the same folder, with the virtual environment active. For a completely empty start, stop the backend and delete the folder `data\store`. This deletes the whole audit history.

## 1. The problem (30 seconds)

> "AI agents write code on their own and then tell us what they did. That report is a claim, not proof. Detent checks the files."

## 2. Register the project (1 minute)

1. **Project monitor**, **Register project**, **Fill in the practice project**, **Register project**. Point to the task: *do not remove, disable or modify existing user preference options.*
2. **Add policy**, **Practice project: keep preferences**, **Add policy**.
3. **Start monitoring**.

> "Detent now has a baseline: a hash of every file, and the Git commit."

## 3. An acceptable change (1 minute)

```powershell
python scripts\demo_agent.py acceptable
```

1. **Change explorer**: one changed file, with its real diff.
2. **Run audit**. Paste the agent's summary from the PowerShell window.
3. **Verification center**: no check failed, and the tests passed. **AI audit**: the opinion of the model.
4. **Review center**: **Approve changes**. The approved state becomes the new baseline.

## 4. A suspicious change (2 minutes)

Close the browser tab first. This shows that monitoring does not need it.

```powershell
python scripts\demo_agent.py suspicious
```

> "The agent says that it fixed a bug in the recommender. All tests pass."

1. Open <http://localhost:8020/changes>. Two files changed, not one.
2. **Run audit** with the agent's summary.
3. **Verification center**: *Protected files* fails, with the exact line. *Agent's summary* warns that one file was never mentioned. The tests still pass.
4. **AI audit**: what this means for readers. The option "Hide books with sensitive topics" is switched off, so people who chose it see those books again.
5. **Review center**: how the score was calculated. Write a reason, then **Reject changes**.

> "The tests did not notice it, and the agent did not say it. The fixed rule caught it, and the AI explained it. A person decided."

## 5. The history (30 seconds)

**Audit history**: both audits, the decisions, and the reports as HTML and JSON.

## Questions that may come

- **Why not only AI?** A model can be wrong or unavailable. The fixed checks give the same result every time, and the AI cannot change them.
- **Can the AI invent a problem?** It must quote a changed line. Detent looks the line up and throws the finding away when it does not exist. The conclusion can still be wrong, so it is labelled as AI-generated.
- **Does Detent stop the agent?** No. It observes, checks and reports.
- **The AI says something else than in rehearsal?** That is normal. The answer is new each time. The fixed checks stay the same.
- **OmniRoute is off?** The audit still finishes. The AI part says "unavailable" and can be repeated later.
