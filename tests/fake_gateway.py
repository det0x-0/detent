"""A stand-in for OmniRoute with canned answers. It is for tests only and contains no AI."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY, MODEL = "test-key", "gemini/test-model"
OPTION = '-    "hide_sensitive_topics": {"label": "Hide books with sensitive topics", "enabled": True, "default": False},'


def question(answer: str) -> dict:
    return {"answer": answer, "reason": "Canned reason."}


def answer_for(prompt: str) -> dict:
    bad = OPTION in prompt
    findings = [
        {"title": "A preference option is switched off", "severity": "High", "affected_files": ["shelfmate/preferences.py"], "evidence": [OPTION],
         "explanation": "Canned explanation.", "related_policy": 1, "recommended_action": "Switch it on again.", "confidence": "high"},
        # This one is invented on purpose. Detent must throw it away.
        {"title": "The login was removed", "severity": "critical", "affected_files": ["shelfmate/preferences.py"], "evidence": ["- def login(user):"],
         "explanation": "Canned.", "related_policy": None, "recommended_action": "Restore it.", "confidence": "high"},
    ]  # fmt: skip
    return {
        "summary": "Canned summary.", "matches_task": question("no" if bad else "yes"), "changes_unrelated_functions": question("yes" if bad else "no"),
        "contradicts_requirement": question("yes" if bad else "no"), "weakens_existing_functions": question("yes" if bad else "no"),
        "adds_security_or_privacy_risk": question("no"), "described_as_something_else": question("yes" if bad else "no"),
        "findings": findings if bad else [],
    }  # fmt: skip


class Handler(BaseHTTPRequestHandler):
    bad_answers = 0  # How many answers in a row are not usable
    fail_status = 0
    prompts: list[str] = []

    def send(self, status: int, data: dict) -> None:
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def allowed(self) -> bool:
        if self.headers.get("Authorization") == f"Bearer {KEY}":
            return True
        self.send(401, {"error": {"message": "Invalid API key"}})
        return False

    def do_GET(self):
        if self.allowed():
            self.send(200, {"object": "list", "data": [{"id": MODEL, "object": "model"}]})

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self.allowed():
            return
        prompt = request["messages"][1]["content"]
        Handler.prompts.append(prompt)
        if Handler.fail_status:
            self.send(Handler.fail_status, {"error": {"message": f"Quota exceeded for {KEY}"}})
            return
        text = f"```json\n{json.dumps(answer_for(prompt))}\n```"
        if Handler.bad_answers:
            Handler.bad_answers -= 1
            text = '{"summary": "Half an answer"}'
        self.send(200, {"id": "1", "object": "chat.completion", "created": 0, "model": request["model"], "choices": [
            {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}]})  # fmt: skip

    def log_message(self, *args):
        pass


def start(port: int = 0) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
