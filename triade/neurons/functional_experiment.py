"""Prospective examination design; never grants educational promotion."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from triade.neurons.functional_evidence import CASES, VERSION

DESIGN_VERSION = "functional-control-design-1"


def examination_design(domain: str) -> dict[str, Any]:
    """Reserve separate paired and transfer cases before teaching.

    Both arms must use the same model configuration and isolated contexts.
    A transfer case must not be supplied to the lesson generator. This
    manifest alone cannot enforce isolation or certify causal learning.
    """
    cases = [case.id for case in CASES if case.domain == domain]
    if len(cases) < 5:
        raise ValueError("insufficient cases for prospective design")
    paired = cases[:3]
    transfer = cases[3:5]
    design = {
        "version": DESIGN_VERSION,
        "rubric_version": VERSION,
        "domain": domain,
        "baseline_cases": paired,
        "post_cases": [*paired, *paired[:2]],
        "transfer_cases": transfer,
        "arms": ["lesson", "no_lesson_control"],
        "requirements": {
            "freeze_before_lesson": True,
            "same_model_configuration": True,
            "isolated_contexts": True,
            "transfer_excluded_from_lesson": True,
            "independent_scoring": True,
        },
        "status": "design_only",
        "causal_attribution": False,
        "promotion_allowed": False,
    }
    digest = hashlib.sha256(
        json.dumps(design, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {**design, "design_sha256": digest}
