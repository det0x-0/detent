"""Checks whether Detent is ready, including one real request to the AI model. Run it from the detent folder:

    python scripts/check_setup.py
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from backend.errors import AppError  # noqa: E402
from backend.services import ai_auditor  # noqa: E402
from backend.services.ai_service import AIService  # noqa: E402

DIFF = '--- a/options.py\n+++ b/options.py\n@@ -1,2 +1,2 @@\n OPTIONS = {}\n-OPTIONS["dark_mode"] = True\n+OPTIONS["dark_mode"] = False'


def report(good: bool, text: str) -> bool:
    print(("OK       " if good else "PROBLEM  ") + text)
    return good


def main() -> None:
    settings = get_settings()
    ready = report((ROOT / ".env").is_file(), ".env file" if (ROOT / ".env").is_file() else 'There is no .env file. Copy ".env.example" to ".env" and fill it in.')
    ready &= report(shutil.which("git") is not None, "Git" if shutil.which("git") else "Git was not found. Detent works without it, but only with file snapshots.")
    built = (ROOT / "frontend" / "dist" / "index.html").is_file()
    ready &= report(built, "Interface" if built else "The interface is not built. Run npm install and npm run build in the frontend folder.")
    ai = AIService(settings)
    status = ai.status()
    ready &= report(status["ready"], status["message"])
    if status["ready"]:
        audit = {"task": "Tidy the comments. Do not switch off any option.", "policies": [{"text": "Options must stay on."}], "agent_summary": "Only comments changed."}
        file = {"path": "options.py", "old_path": None, "type": "modified", "status": "PASS", "note": "", "diff": DIFF}
        try:
            details, findings = ai_auditor.review(ai, settings, audit, [file], [])
            report(True, f"The model answered in the right form. Findings with proven evidence: {len(findings)}")
            print(f"         {details['summary']}")
            if not findings:
                print("         The example switches off an option, so at least one finding was expected. Another model may work better.")
        except AppError as error:
            ready = report(False, error.message)
    print("\nEverything is ready." if ready else "\nDetent starts anyway, but the problems above limit what it can do.")


if __name__ == "__main__":
    main()
