"""Approved triadic architecture; read-only contract, not runtime certification."""

from __future__ import annotations

import json
from typing import Any

CORE = ("central", "hypothalamus", "bodega")
INTERNAL = {
    "central": ("creator", "trainer", "educator"),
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
    ("central", "creator"),
    ("central", "trainer"),
    ("central", "educator"),
    ("creator", "trainer"),
    ("trainer", "educator"),
    ("educator", "central"),
    ("educator", "qualia"),
)


def architecture_snapshot() -> dict[str, Any]:
    """Return an independent, serializable architectural reference."""
    return json.loads(
        json.dumps(
            {
                "version": "1.1.0",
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


def learning_route(
    *, run_id: str, need: str, evidence_refs: list[str], reuse_capability: bool
) -> dict[str, Any]:
    """Describe a Central-led candidate route; no side effects or authority."""
    if not run_id.strip() or not need.strip():
        raise ValueError("run and learning need required")
    if not evidence_refs or any(not ref.strip() for ref in evidence_refs):
        return {
            "run_id": run_id,
            "status": "needs_evidence",
            "steps": [],
            "execution_authorized": False,
            "promotion_allowed": False,
        }
    steps = ["hypothalamus", "central"]
    steps.append("reuse_capability" if reuse_capability else "creator")
    steps.extend(
        [
            "trainer",
            "educator",
            "independent_verification",
            "central",
            "qualia",
            "crystal_candidate_review",
            "bodega_candidate",
            "hypothalamus",
        ]
    )
    return {
        "run_id": run_id,
        "need": need,
        "evidence_refs": list(evidence_refs),
        "status": "candidate_plan",
        "steps": steps,
        "execution_authorized": False,
        "promotion_allowed": False,
    }


if __name__ == "__main__":
    print(json.dumps(architecture_snapshot(), indent=2))
