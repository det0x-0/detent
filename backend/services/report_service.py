"""Writes an audit as a JSON file or as one self-contained HTML page."""

import json
from datetime import datetime
from html import escape
from pathlib import Path

from ..config import APP_VERSION
from ..database.database import now

NOTE = "AI findings are an opinion of a language model. Their quoted lines were compared with the real diffs, but their conclusions are not proof."

STYLE = """
:root{color-scheme:light}*{box-sizing:border-box}body{font:15px/1.55 "Segoe UI",system-ui,sans-serif;color:#1d2023;background:#fff;max-width:980px;margin:0 auto;padding:40px 24px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:18px;margin:36px 0 10px;padding-bottom:6px;border-bottom:1px solid #d9dcdf}h3{font-size:15px;margin:0 0 4px}
p{margin:4px 0}.muted{color:#5d646b}code,pre,.mono{font-family:Consolas,"Cascadia Mono",monospace;font-size:13px}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:7px 10px 7px 0;border-bottom:1px solid #e6e8ea;vertical-align:top}th{font-weight:600;color:#5d646b}
.score{display:flex;gap:20px;align-items:baseline;margin:20px 0;padding:16px 18px;border:1px solid #d9dcdf;border-radius:8px}.score b{font-size:34px;line-height:1}
.tag{display:inline-block;padding:1px 8px;border-radius:4px;font-size:12px;font-weight:600;border:1px solid;white-space:nowrap}
.FAIL,.critical,.rejected{color:#a52222;background:#fdf0f0}.high{color:#a4491a;background:#fdf3ed}.WARNING,.medium,.investigating,.pending{color:#7a5600;background:#fdf7e6}
.PASS,.clear,.approved{color:#0b6b1a;background:#eef8f0}.low,.SKIPPED,.not_needed{color:#4c545b;background:#f3f4f5}
.item{padding:14px 0;border-bottom:1px solid #e6e8ea;break-inside:avoid}pre{background:#f6f7f8;border:1px solid #e6e8ea;border-radius:6px;padding:10px 12px;white-space:pre-wrap;word-break:break-word;margin:8px 0}
pre .a{color:#0b6b1a}pre .d{color:#a52222}pre .h{color:#5d646b}
"""


def _tag(value: str, label: str | None = None) -> str:
    return f'<span class="tag {escape(value)}">{escape(label or value.replace("_", " "))}</span>'


def _time(value: str | None) -> str:
    return datetime.fromisoformat(value).astimezone().strftime("%d %b %Y, %H:%M:%S") if value else "–"


def _evidence(items: list[dict]) -> str:
    if not items:
        return ""
    lines = []
    for item in items:
        place = f"{item['path']}{':' + str(item['line']) if item['line'] else ''}"
        sign = {"+": "a", "-": "d"}.get(item["text"][:1], "")
        lines.append(f'<span class="h">{escape(place)}</span>{"  " if place else ""}<span class="{sign}">{escape(item["text"])}</span>')
    return f"<pre>{chr(10).join(lines)}</pre>"


def _diff(diff: str) -> str:
    kinds = {"+": "a", "-": "d", "@": "h"}
    return "<pre>" + "\n".join(f'<span class="{kinds.get(line[:1], "")}">{escape(line)}</span>' for line in diff.split("\n")) + "</pre>"


def _finding(finding: dict) -> str:
    extra = f' {_tag("low", "accepted risk")}' if finding["accepted"] else ""
    policy = f'<p><b>Policy:</b> {escape(finding["policy"])}</p>' if finding["policy"] else ""
    sure = f'<p class="muted">Confidence of the AI: {escape(finding["confidence"])}</p>' if finding["confidence"] else ""
    return (
        f'<div class="item"><h3>{_tag(finding["severity"])} {escape(finding["title"])}{extra}</h3><p>{escape(finding["explanation"])}</p>'
        f'{_evidence(finding["evidence"])}{policy}<p><b>Recommended:</b> {escape(finding["action"])}</p>{sure}</div>'
    )


def as_json(audit: dict) -> str:
    return json.dumps({"report": "Detent audit report", "version": APP_VERSION, "created_at": now(), "note": NOTE, "audit": audit}, ensure_ascii=False, indent=2)


def as_html(audit: dict) -> str:
    risk, ai = audit["risk"], audit["ai"]
    own = [f for f in audit["findings"] if f["source"] == "deterministic"]
    by_ai = [f for f in audit["findings"] if f["source"] == "ai"]
    title = f"Audit {audit['id']}: {audit['project']['name']}"
    out = [f'<h1>{escape(title)}</h1><p class="muted">{escape(audit["project"]["path"])}<br>Started {_time(audit["created_at"])}. Baseline: {escape(audit["baseline_label"])}</p>']
    if risk:
        rest = f" After accepted risks: {risk['open_score']}." if risk["open_score"] != risk["score"] else ""
        out.append(f'<div class="score"><b>{risk["score"]}</b><div>{_tag(risk["level"])} {escape(risk["verdict"])}<br><span class="muted">Risk score from 0 to 100, calculated with fixed rules.{rest}</span></div></div>')
    out.append(f'<p><b>Review status:</b> {_tag(audit["review_status"])}</p>')
    if audit["error"]:
        out.append(f"<p><b>Error:</b> {escape(audit['error'])}</p>")
    out.append(f"<h2>Task given to the agent</h2><p>{escape(audit['task']) or 'Not entered'}</p>")
    if audit["agent_summary"]:
        out.append(f"<h2>What the agent says it did</h2><p class='muted'>This is a claim, not evidence.</p><p>{escape(audit['agent_summary'])}</p>")
    if risk and risk["parts"]:
        rows = "".join(f"<tr><td>{p['points']:g}</td><td>{escape(p['label'])}{' (accepted risk)' if p['accepted'] else ''}</td><td class='muted'>{escape(p['reason'])}</td></tr>" for p in risk["parts"])
        out.append(f"<h2>How the score was calculated</h2><table><tr><th>Points</th><th>Reason</th><th>Rule</th></tr>{rows}</table>")
    out.append("<h2>Deterministic checks</h2><table><tr><th>Result</th><th>Check</th><th>Explanation</th></tr>")
    for check in audit["checks"]:
        policy = f"<br><span class='muted'>Policy: {escape(check['policy'])}</span>" if check["policy"] else ""
        out.append(f"<tr><td>{_tag(check['status'], 'NOT RUN' if check['status'] == 'SKIPPED' else None)}</td><td>{escape(check['name'])}</td><td>{escape(check['explanation'])}{policy}</td></tr>")
    out.append("</table>")
    if own:
        out.append("<h2>Findings of the deterministic checks</h2>" + "".join(map(_finding, own)))
    out.append("<h2>AI analysis</h2>")
    if ai:
        out.append(f"<p class='muted'>{escape(NOTE)} Model: {escape(ai['model'])}</p><p>{escape(ai['summary'])}</p>" + ("".join(map(_finding, by_ai)) or "<p>The AI reported no finding.</p>"))
        if ai["left_out"]:
            out.append("<p><b>Not or only partly seen by the AI:</b></p><ul>" + "".join(f"<li><code>{escape(x['path'])}</code>: {escape(x['reason'])}</li>" for x in ai["left_out"]) + "</ul>")
        if ai["rejected"]:
            out.append(f"<p class='muted'>{len(ai['rejected'])} AI finding(s) without provable evidence were left out of the result and the score.</p>")
    else:
        out.append(f"<p>Not available. {escape(audit['ai_message'])}</p>")
    if tests := audit["tests"]:
        out.append(f"<h2>Tests</h2><p>{escape(tests['message'])}</p>")
        if tests["command"]:
            out.append(f"<pre>$ {escape(tests['command'])}\n{escape((tests['stdout'] + tests['stderr']).strip())}</pre>")
    out.append(f"<h2>Changed files ({len(audit['files'])})</h2>")
    for file in audit["files"]:
        counts = f"+{file['additions']} −{file['deletions']}" if file["additions"] is not None else ""
        old = f", before: {escape(file['old_path'])}" if file["old_path"] else ""
        out.append(f"<div class='item'><h3><code>{escape(file['path'])}</code> {_tag(file['status'])}</h3><p class='muted'>{file['type']}{old} {counts}</p>{_diff(file['diff']) if file['diff'] else '<p>' + escape(file['note']) + '</p>'}</div>")
    out.append("<h2>Human decisions</h2>")
    for review in audit["reviews"]:
        names = "".join(f"<li>{escape(f['title'])}</li>" for f in review["findings"])
        out.append(f"<div class='item'><h3>{escape(review['decision'].replace('_', ' '))} by {escape(review['reviewer'])}</h3><p class='muted'>{_time(review['created_at'])}, status {escape(review['previous_status'])} to {escape(review['new_status'])}</p><p>{escape(review['comment'])}</p>{f'<p>Findings reviewed:</p><ul>{names}</ul>' if names else ''}</div>")
    if not audit["reviews"]:
        out.append("<p>No decision yet.</p>")
    out.append(f'<p class="muted" style="margin-top:40px">Made by Detent {APP_VERSION} on {_time(now())}. Detent observes and checks changes. It does not prevent or undo them.</p>')
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{escape(title)}</title><style>{STYLE}</style></head><body>{"".join(out)}</body></html>'


def save(folder: Path, audit: dict, kind: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"detent-audit-{audit['id']}.{kind}"
    file.write_text(as_json(audit) if kind == "json" else as_html(audit), encoding="utf-8")
    return file
