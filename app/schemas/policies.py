"""Bounded declarative policy input; no executable source from HTTP."""

from typing import Literal

from pydantic import Field, model_validator

from app.schemas.registry import StrictModel

Effect = Literal["ALLOW", "DENY", "REQUIRE_APPROVAL"]


class PolicyTarget(StrictModel):
    agent_id: int = Field(gt=0, strict=True, le=9223372036854775807)
    tool_name: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,128}$")
    definition_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    action: Literal["read", "write"]
    resource: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")


class PolicyRule(PolicyTarget):
    effect: Effect


class PolicyDraft(StrictModel):
    rules: list[PolicyRule] = Field(max_length=64)

    @model_validator(mode="after")
    def unique_rules(self):
        keys = [tuple(rule.model_dump().values()) for rule in self.rules]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate rule")
        return self


class PolicyRevision(StrictModel):
    expected_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class PolicyEdit(PolicyDraft, PolicyRevision):
    pass


class PolicyTest(PolicyRevision):
    target: PolicyTarget
    expected: Effect
