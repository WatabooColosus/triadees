"""Exhaustive deterministic boundary-grid audit, not an inference benchmark."""

from __future__ import annotations

import json
from collections import Counter
from itertools import product

from triade.hypothalamus.prompt_profile import propose_prompt_profile

VALUES = (0.0, 0.59, 0.6, 0.69, 0.7, 0.79, 0.8, 1.0)
RISKS = ("low", "medium", "high", "critical")


def audit() -> dict[str, object]:
    counts: Counter[str] = Counter()
    for h, p, d, c, u, load, risk in product(*([VALUES] * 6), RISKS):
        result = propose_prompt_profile(
            humility=h,
            patience=p,
            diligence=d,
            curiosity=c,
            uncertainty=u,
            load=load,
            risk=risk,
        )
        expected = "candidate_profile"
        if risk in {"high", "critical"}:
            expected = "safety_review"
        elif load >= 0.8:
            expected = "resource_review"
        assert result["status"] == expected
        assert result["preserve_user_request"] is True
        assert result["preserve_system_policy"] is True
        assert result["execution_authorized"] is False
        assert result["promotion_allowed"] is False
        expected_in = []
        expected_out = []
        if expected == "candidate_profile":
            if u >= 0.6 or h >= 0.7:
                expected_in.append("separate_assumptions_from_evidence")
                expected_out.append("state_material_uncertainty")
            if c >= 0.7:
                expected_in.append("identify_relevant_knowledge_gaps")
            if p >= 0.7:
                expected_out.append("explain_steps_when_helpful")
            if d >= 0.7:
                expected_out.append("check_requested_deliverables")
        assert result["input_hints"] == expected_in
        assert result["output_hints"] == expected_out
        counts[expected] += 1
    return {
        "method": "deterministic_boundary_grid",
        "combinations": sum(counts.values()),
        "counts": dict(counts),
        "model_calls": 0,
        "promotion_allowed": False,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True))
