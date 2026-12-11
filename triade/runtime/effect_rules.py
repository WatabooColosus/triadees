"""Dependency-free rules shared by effect receipts and bounded mobile probes."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Literal, get_args

from triade.runtime.task_status import TERMINAL_FAILURE


ExecutionStatus = Literal[
    "completed",
    "blocked",
    "skipped",
    "dry_run",
    "observed",
    "cancelled",
    "failed",
    "dead_letter",
    "timeout",
    "lease_lost",
    "deferred",
]


def require_verification_evidence(
    *,
    verified: bool,
    postcondition: dict[str, Any],
    evidence_refs: list[str],
    verifier: str,
    rollback_required: bool,
    rollback_ref: str | None,
    irreversible: bool,
) -> None:
    if verified:
        if postcondition.get("passed") is not True:
            raise ValueError("verified_effect_requires_passing_postcondition")
        if not evidence_refs:
            raise ValueError("verified_effect_requires_evidence")
        if not verifier.strip():
            raise ValueError("verified_effect_requires_verifier")
        if rollback_required and not rollback_ref:
            raise ValueError("reversible_effect_requires_rollback_ref")
        if rollback_required and irreversible:
            raise ValueError("effect_cannot_be_reversible_and_irreversible")


def observe_file_effect(
    path: str | Path,
    expected_sha256: str,
    *,
    rollback_ref: str | None = None,
    rollback_required: bool = False,
) -> dict[str, Any]:
    """Observe bytes, not execution authority or the truth of arbitrary claims."""
    target = Path(path)
    exists = target.is_file()
    actual = None
    if exists:
        digest = hashlib.sha256()
        with target.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        actual = digest.hexdigest()
    passed = exists and actual == expected_sha256
    fields: dict[str, Any] = {
        "action": "write_file",
        "target": str(target),
        "execution": {"expected_sha256": expected_sha256},
        "postcondition": {"passed": passed, "exists": exists, "sha256": actual},
        "verified": passed,
        "verifier": "sha256_file_verifier",
        "evidence_refs": [str(target)] if exists else [],
        "rollback_ref": rollback_ref,
        "rollback_required": rollback_required,
    }
    require_verification_evidence(
        verified=passed,
        postcondition=fields["postcondition"],
        evidence_refs=fields["evidence_refs"],
        verifier=fields["verifier"],
        rollback_required=rollback_required,
        rollback_ref=rollback_ref,
        irreversible=False,
    )
    return fields


def require_execution_truth(
    *,
    status: str,
    executed: bool,
    effect_applied: bool,
    evidence: list[str],
    observation_justification: str | None,
    postconditions: dict[str, Any],
    receipt_verified: bool,
    artifacts: list[str],
) -> None:
    """Shared semantic gate; receipt authenticity and authority are separate."""
    if status not in get_args(ExecutionStatus):
        raise ValueError("unknown_execution_status")
    if any(
        type(flag) is not bool for flag in (executed, effect_applied, receipt_verified)
    ):
        raise ValueError("execution_flags_require_boolean")
    non_executed = {"blocked", "skipped", "dry_run", "observed", "deferred"}
    if status == "completed":
        if not executed:
            raise ValueError("completed_requires_executed_true")
        if not evidence and not observation_justification:
            raise ValueError("completed_requires_evidence_or_observation_justification")
        if postconditions.get("effect_expected") and not effect_applied:
            raise ValueError("completed_effect_requires_effect_applied_true")
        if not receipt_verified:
            raise ValueError("completed_requires_verified_effect_receipt")
        if postconditions.get("artifact_required") and not artifacts:
            raise ValueError("completed_requires_artifact")
    if status in non_executed and executed:
        raise ValueError(f"{status}_requires_executed_false")
    if status in TERMINAL_FAILURE and postconditions.get("passed") is True:
        raise ValueError("failed_result_cannot_claim_passing_postcondition")
    if status == "dry_run" and effect_applied:
        raise ValueError("dry_run_cannot_apply_effect")
