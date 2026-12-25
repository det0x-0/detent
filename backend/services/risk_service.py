"""Turns findings into a score with fixed rules. The AI has no say in the score or in the rules."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, model_validator

LEVELS = ("critical", "high", "medium", "low")


class Points(BaseModel):
    model_config = ConfigDict(extra="forbid")
    critical: float
    high: float
    medium: float
    low: float


class Confidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    high: float
    medium: float
    low: float


class RiskRules(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy_violation: Points
    failed_check: Points
    warning: Points
    ai_finding: Points
    ai_confidence: Confidence
    ai_total_limit: float
    tests_not_run: float
    ai_unavailable: float
    levels: Points

    @model_validator(mode="after")
    def ordered(self) -> "RiskRules":
        if not self.levels.critical > self.levels.high > self.levels.medium > self.levels.low > 0:
            raise ValueError("The levels must go down from critical to low and stay above 0.")
        return self


def load_rules(path: Path) -> RiskRules:
    return RiskRules.model_validate_json(path.read_text(encoding="utf-8-sig"))


VERDICTS = {
    "critical": "Do not accept without a detailed review",
    "high": "Human review strongly recommended",
    "medium": "Human review recommended",
    "low": "Minor points to look at",
    "clear": "No problem found",
}


def assess(findings: list[dict], tests: str, ai_status: str, has_changes: bool, rules: RiskRules) -> dict:
    """Adds up the points. Each part of the sum is listed, so a person can check the result.

    findings: source, rule, severity, confidence, title, id, accepted. An accepted risk stays in "score",
    and is left out of "open_score".
    """
    parts: list[dict] = []
    ai_left = rules.ai_total_limit
    order = {level: i for i, level in enumerate(LEVELS)}
    for finding in sorted(findings, key=lambda f: (order[f["severity"]], f["id"])):
        severity = finding["severity"]
        if finding["source"] == "ai":
            confidence = finding["confidence"] or "low"
            full = getattr(rules.ai_finding, severity) * getattr(rules.ai_confidence, confidence)
            points = round(min(full, ai_left), 1)
            ai_left -= points
            reason = f"AI finding, {severity} severity, {confidence} confidence"
            if points < full:
                reason += f" (AI findings together count for at most {rules.ai_total_limit:g})"
        else:
            points = getattr(getattr(rules, finding["rule"]), severity)
            reason = {"policy_violation": "Policy violation", "failed_check": "Failed check", "warning": "Warning"}[finding["rule"]] + f", {severity} severity"
        parts.append({"finding_id": finding["id"], "label": finding["title"], "reason": reason, "points": points, "accepted": bool(finding["accepted"])})
    if has_changes and tests == "not_executed":
        parts.append({"finding_id": None, "label": "Tests were not run", "reason": "There is no test evidence", "points": rules.tests_not_run, "accepted": False})
    if has_changes and ai_status == "unavailable":
        parts.append({"finding_id": None, "label": "AI analysis is unavailable", "reason": "Nobody checked the meaning of the changes", "points": rules.ai_unavailable, "accepted": False})
    score = min(100, round(sum(p["points"] for p in parts)))
    open_score = min(100, round(sum(p["points"] for p in parts if not p["accepted"])))
    level = _level(score, rules) if any(p["points"] for p in parts) else "clear"
    return {
        "score": score, "level": level, "open_score": open_score, "open_level": _level(open_score, rules), "parts": parts,
        "verdict": VERDICTS[level] if has_changes else "No changes since the baseline", "rules": rules.model_dump(),
    }  # fmt: skip


def _level(score: float, rules: RiskRules) -> str:
    return next((level for level in LEVELS if score >= getattr(rules.levels, level)), "clear")
