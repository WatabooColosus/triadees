"""Compare the Rust projected validator against original Pydantic contracts."""

import itertools
import subprocess
import sys

from pydantic import ValidationError

from triade.runtime.execution_result import ExecutionResult
from triade.runtime.task_status import ALL_STATES


def original(state, bits):
    (
        executed,
        effect,
        evidence,
        justification,
        expected,
        required,
        artifact,
        passed,
        has_receipt,
        verified,
        receipt_passed,
        receipt_evidence,
        verifier,
        rollback,
        rollback_ref,
        irreversible,
    ) = map(bool, bits)
    receipt = (
        {
            "action": "lab",
            "target": "fixture",
            "verified": verified,
            "postcondition": {"passed": receipt_passed},
            "evidence_refs": ["fixture"] if receipt_evidence else [],
            "verifier": "lab" if verifier else "",
            "rollback_required": rollback,
            "rollback_ref": "fixture" if rollback_ref else None,
            "irreversible": irreversible,
        }
        if has_receipt
        else None
    )
    try:
        ExecutionResult(
            status=state,
            executed=executed,
            effect_applied=effect,
            evidence=["fixture"] if evidence else [],
            observation_justification="fixture" if justification else None,
            artifacts=["fixture"] if artifact else [],
            postconditions={
                "effect_expected": expected,
                "artifact_required": required,
                "passed": passed,
            },
            effect_receipt=receipt,
        )
        return "accept"
    except ValidationError:
        return "reject"


def main():
    cases = []
    # All combinations of execution flags, with no receipt and with one
    # structurally valid receipt. Include every original persisted state.
    for state in sorted(ALL_STATES | {"unknown"}):
        for bits in itertools.product((0, 1), repeat=8):
            for receipt in ((0,) * 8, (1, 1, 1, 1, 1, 0, 0, 0)):
                cases.append((state, bits + receipt))
    # Every receipt flag combination against an otherwise valid completion.
    for receipt in itertools.product((0, 1), repeat=8):
        cases.append(("completed", (1, 1, 1, 0, 1, 1, 1, 1) + receipt))
    lines = [state + " " + " ".join(map(str, bits)) for state, bits in cases]
    result = subprocess.run(
        [sys.argv[1]],
        input="\n".join(lines) + "\n",
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    actual = result.stdout.splitlines()
    expected = [original(state, bits) for state, bits in cases]
    if len(actual) != len(expected):
        raise AssertionError("result count mismatch")
    for case, want, got in zip(cases, expected, actual, strict=True):
        if want != got:
            raise AssertionError((case, want, got))
    print(f"RUST_EXECUTION_PARITY_PASS cases={len(cases)}")


if __name__ == "__main__":
    main()
