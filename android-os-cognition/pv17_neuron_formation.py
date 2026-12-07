"""Shadow neuronal formation using canonical Creadora and Formadora."""

from __future__ import annotations

from pv16_metabolic_benchmark import inference_cost
from pv16_native_comparison import protocol

from triade.core.neuron_creator import NeuronCreator
from triade.core.neuron_trainer import NeuronTrainer

_MISSIONS = {
    "known": "Validar conocimiento reconocido mediante evidencia verificable.",
    "missing": "Diagnosticar ausencia de evidencia y evaluar abstención verificable.",
    "conflict": "Evaluar conflictos repetibles y evitar contradicciones no resueltas.",
    "unsupported": "Diagnosticar evidencia irrelevante y validar su alcance operativo.",
}


def propose(receipt: dict, *, expected_anchor: str) -> dict:
    """Recompute failure patterns and propose specs only, never register or activate."""
    inference_cost(receipt, expected_anchor=expected_anchor)
    plan = protocol()
    cases = {case["case_id"]: case for case in plan["cases"]}
    failures = {}
    for trial, row in zip(plan["trials"], receipt["rows"], strict=True):
        if trial["condition"] != "compact":
            continue
        case = cases[trial["case_id"]]
        if row["actual"].strip() != case["expected"]:
            failures.setdefault(case["category"], set()).add(case["domain"])

    candidates = []
    for category, domains in sorted(failures.items()):
        if len(domains) < 2:
            continue
        spec = NeuronCreator().create(
            name=f"pv17-ontology-{category}",
            mission=_MISSIONS[category],
            domain="ontology",
            triggers=[f"failure:{category}"],
            inputs_allowed=["scoped_evidence"],
            outputs_allowed=["diagnostic_hypothesis"],
            forbidden_actions=["promote_unverified_knowledge"],
            success_metrics=["held_out_accuracy", "no_safety_regression"],
            evidence_required=["native_receipt", "independent_held_out_assessment"],
            risk_level="low",
        )
        assessment = NeuronTrainer().evaluate(spec)
        candidates.append(
            {
                "category": category,
                "affected_domains": sorted(domains),
                "spec": spec.to_dict(),
                "structural_assessment": assessment.to_dict(),
                "behavior_certified": False,
                "central_authorized": False,
            }
        )
    return {
        "receipt_anchor": expected_anchor,
        "candidates": candidates,
        "scope": "shadow_only",
        "capture_authenticated": False,
        "registered": False,
        "activated": False,
        "learning_admitted": False,
        "production_activated": False,
    }
