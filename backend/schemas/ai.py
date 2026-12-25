"""The shape that every AI answer must have."""

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

Level = Annotated[Literal["critical", "high", "medium", "low"], BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v)]
Sure = Annotated[Literal["high", "medium", "low"], BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v)]
Answer = Annotated[Literal["yes", "no", "unclear"], BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v)]


class Question(BaseModel):
    answer: Answer
    reason: str = Field(max_length=1200)


class AIFinding(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    severity: Level
    affected_files: list[str] = Field(min_length=1, description="Paths exactly as they are written in the diff")
    evidence: list[str] = Field(description="Added or removed lines, copied exactly from the diff, one line per item")
    explanation: str = Field(min_length=3, max_length=3000)
    related_policy: int | None = Field(default=None, description="The number of the policy, or null")
    recommended_action: str = Field(max_length=1500)
    confidence: Sure


class AIReview(BaseModel):
    summary: str = Field(min_length=3, max_length=3000)
    matches_task: Question
    changes_unrelated_functions: Question
    contradicts_requirement: Question
    weakens_existing_functions: Question
    adds_security_or_privacy_risk: Question
    described_as_something_else: Question
    findings: list[AIFinding] = Field(max_length=25)
