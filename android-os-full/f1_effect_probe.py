"""Bounded file postcondition observation using canonical shared rules."""

import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from triade.runtime import effect_rules


def run(package):
    expected = package / "triade/runtime/effect_rules.py"
    assert Path(effect_rules.__file__).resolve() == expected.resolve()
    with TemporaryDirectory(prefix="f1-effect-") as folder:
        target = Path(folder) / "fixture.txt"
        data = b"synthetic observation"
        digest = hashlib.sha256(data).hexdigest()
        target.write_bytes(data)
        valid = effect_rules.observe_file_effect(target, digest)
        assert valid["verified"] is True
        assert valid["postcondition"]["sha256"] == digest
        target.write_bytes(b"altered")
        assert not effect_rules.observe_file_effect(target, digest)["verified"]
        target.unlink()
        assert not effect_rules.observe_file_effect(target, digest)["verified"]
        target.write_bytes(data)
        try:
            effect_rules.observe_file_effect(target, digest, rollback_required=True)
        except ValueError as exc:
            assert str(exc) == "reversible_effect_requires_rollback_ref"
        else:
            raise AssertionError("missing rollback reference accepted")
        receipt = effect_rules.observe_file_effect(target, digest)
        arguments = {
            "status": "completed",
            "executed": True,
            "effect_applied": True,
            "evidence": receipt["evidence_refs"],
            "observation_justification": None,
            "postconditions": {"effect_expected": True, "artifact_required": True},
            "receipt_verified": receipt["verified"],
            "artifacts": [str(target)],
        }
        effect_rules.require_execution_truth(**arguments)
        rejected = (
            ({"receipt_verified": False}, "completed_requires_verified_effect_receipt"),
            ({"executed": False}, "completed_requires_executed_true"),
            (
                {"effect_applied": False},
                "completed_effect_requires_effect_applied_true",
            ),
            ({"artifacts": []}, "completed_requires_artifact"),
            ({"status": "unknown"}, "unknown_execution_status"),
            ({"executed": 1}, "execution_flags_require_boolean"),
        )
        for changes, reason in rejected:
            try:
                effect_rules.require_execution_truth(**{**arguments, **changes})
            except ValueError as exc:
                assert str(exc) == reason
            else:
                raise AssertionError(reason)
        return {
            "status": "PASS",
            "scope": "canonical_file_postcondition_host_fixture",
            "matching_bytes": True,
            "changed_bytes_rejected": True,
            "missing_file_rejected": True,
            "missing_rollback_reference_rejected": True,
            "execution_truth_rules_exercised": True,
            "execution_negative_cases": len(rejected),
            "full_effect_receipt_ported": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
