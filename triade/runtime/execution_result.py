"""Canonical, truthful result contract for governed autonomous execution."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from triade.runtime.effect_receipt import EffectReceipt
from triade.runtime.effect_rules import ExecutionStatus as ExecutionStatus
from triade.runtime.effect_rules import require_execution_truth


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class ExecutionResult(BaseModel):
    status: ExecutionStatus
    executed: bool
    effect_applied: bool = False
    retryable: bool = False
    error_code: str | None = None
    message: str = ""
    artifacts: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    resource_usage: dict[str, Any] = Field(default_factory=dict)
    postconditions: dict[str, Any] = Field(default_factory=dict)
    rollback: dict[str, Any] = Field(default_factory=dict)
    effect_receipt: EffectReceipt | None = None
    observation_justification: str | None = None
    started_at: str = Field(default_factory=utc_now)
    finished_at: str = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def enforce_truth(self) -> ExecutionResult:
        require_execution_truth(
            status=self.status,
            executed=self.executed,
            effect_applied=self.effect_applied,
            evidence=self.evidence,
            observation_justification=self.observation_justification,
            postconditions=self.postconditions,
            receipt_verified=(
                self.effect_receipt.verified if self.effect_receipt else False
            ),
            artifacts=self.artifacts,
        )
        return self
