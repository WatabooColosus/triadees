"""Dependency-free rules shared by effect receipts and bounded mobile probes."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any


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
    fields = {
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
