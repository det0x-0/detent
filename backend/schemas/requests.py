from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from ..services.test_runner import split_command

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20_000)]
Pattern = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Command = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
Kind = Literal["protected_files", "protected_lines", "no_delete", "allowed_scope", "no_new_dependencies", "keep_endpoints", "guidance"]
Severity = Literal["critical", "high", "medium", "low"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _command(value: str | None) -> str | None:
    if value:
        split_command(value)
    return value


class ProjectIn(Strict):
    name: Short
    path: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    description: Long = ""
    task: Long = ""
    test_command: Command = ""
    test_timeout: int = Field(120, ge=1, le=3600)
    ignored: list[Pattern] = Field([], max_length=200)
    check_command = field_validator("test_command")(_command)


class ProjectPatch(Strict):
    name: Short | None = None
    description: Long | None = None
    task: Long | None = None
    test_command: Command | None = None
    test_timeout: int | None = Field(None, ge=1, le=3600)
    ignored: list[Pattern] | None = Field(None, max_length=200)
    check_command = field_validator("test_command")(_command)


class StartIn(Strict):
    new_baseline: bool = False


class PolicyIn(Strict):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    kind: Kind = "guidance"
    patterns: list[Pattern] = Field([], max_length=100)
    terms: list[Pattern] = Field([], max_length=100)
    severity: Severity = "high"
    enabled: bool = True

    @model_validator(mode="after")
    def complete(self) -> "PolicyIn":
        if self.kind in ("protected_files", "allowed_scope") and not self.patterns:
            raise ValueError("Enter at least one file or folder for this kind of policy.")
        if self.kind == "protected_lines" and not (self.patterns or self.terms):
            raise ValueError("Enter files, words or both for this kind of policy.")
        return self


class PolicyPatch(Strict):
    enabled: bool


class AuditIn(Strict):
    agent_summary: Long = ""


class ReviewIn(Strict):
    decision: Literal["approve", "reject", "investigate", "accept_risk", "comment"]
    comment: Long = ""
    reviewer: Short = "Reviewer"
    finding_ids: list[int] = Field([], max_length=500)
    new_baseline: bool = False
