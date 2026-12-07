"""Approved triadic architecture; read-only contract, not runtime certification."""

from __future__ import annotations

import json
from typing import Any

CORE = ("central", "hypothalamus", "bodega")
INTERNAL = {
    "central": ("creator", "trainer"),
    "hypothalamus": ("pv7", "curiosity", "prompt_in", "prompt_out", "qualia"),
    "bodega": ("memory", "indexing", "history"),
    "qualia": ("ontology",),
}
LAYERS = {
    "identity": (*CORE, "crystal"),
    "regulation": (
        "metabolism",
        "pulse",
        "supervisor",
        "scheduler",
        "workers",
        "safety",
        "governance",
        "verification",
    ),
    "software": ("models", "router", "apis", "apps", "os", "drivers"),
    "hardware": ("cpu", "gpu", "ram", "storage", "battery", "sensors", "network"),
}
LINKS = (
    ("central", "hypothalamus"),
    ("hypothalamus", "central"),
    ("central", "bodega"),
    ("bodega", "central"),
    ("hypothalamus", "bodega"),
    ("bodega", "hypothalamus"),
    ("ontology", "qualia"),
    ("qualia", "crystal"),
    ("crystal", "qualia"),
    ("crystal", "bodega"),
    ("bodega", "crystal"),
)


def architecture_snapshot() -> dict[str, Any]:
    """Return an independent, serializable architectural reference."""
    return json.loads(
        json.dumps(
            {
                "version": "1.0.0",
                "kind": "design_contract",
                "core": CORE,
                "internal": INTERNAL,
                "layers": LAYERS,
                "links": LINKS,
                "runtime_certified": False,
            }
        )
    )


def review_experience(
    *, evidence: list[str], verified: bool, contradictions: list[str]
) -> str:
    """Screen only; even verified evidence never promotes stable identity here."""
    if (
        verified is not True
        or not isinstance(evidence, list)
        or not evidence
        or any(not isinstance(item, str) or not item.strip() for item in evidence)
        or not isinstance(contradictions, list)
        or contradictions
    ):
        return "blocked"
    return "candidate_for_governed_review"


if __name__ == "__main__":
    print(json.dumps(architecture_snapshot(), indent=2))
