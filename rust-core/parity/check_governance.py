"""Original neuron status/effect matrix projection."""

import subprocess
import sys

from triade.core.contracts import IDENTITY_CORE_FORBIDDEN_EFFECTS, NEURON_STATUS_EFFECTS

statuses = (
    "candidate",
    "experimental",
    "active_assistant",
    "trusted_worker",
    "stable",
    "rejected",
    "needs_changes",
)
effects = (
    "observe",
    "diagnose",
    "propose_learning",
    "influence_plan",
    "influence_response",
    "write_experimental_memory",
    "request_stable_promotion",
)
expected = [
    str(
        int(
            effect in NEURON_STATUS_EFFECTS.get(status, ())
            and not (identity and effect in IDENTITY_CORE_FORBIDDEN_EFFECTS)
        )
    )
    for status in statuses
    for effect in effects
    for identity in (False, True)
]
actual = subprocess.check_output([sys.argv[1]], text=True, timeout=30).splitlines()
assert actual == expected
print(f"RUST_NEURON_EFFECT_PARITY_PASS cases={len(expected)}")
