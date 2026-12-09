"""PV32.3: preregister alternative formation methods; no execution grant."""

import json
import sys

from echo_evaluation import HELD_OUT
from pv31_independent_review import digest
from pv31_integral_review import _load
from pv31_transfer_evaluation import CASES
from pv32_central_mission import direct

EXAMPLES = (
    ("¿Dónde queda el puerto?", "donde queda el puerto", True),
    ("Describe la nube", "La nube contiene gotas", False),
    ("Código 42", "codigo 43", False),
    ("¡Pulso recibido!", "pulso recibido", True),
)
METHODS = (
    ("contrastive_examples", "model_context", 8),
    ("recoverable_procedure", "structured_knowledge", 0),
    ("specialized_detector", "bounded_symbolic_capability", 0),
)
SUPPORTED = {
    "compare_formation_methods",
    "reduce_context_dependency",
    "test_recoverable_knowledge",
    "refine_curriculum",
}


def prepare(curriculum, transfer, source_commit):
    central = direct(curriculum, transfer, source_commit)
    mission = central["selected_mission"]
    base = {
        "scope": "pv32_adaptive_formation_proposal",
        "central_mission_sha256": central["mission_sha256"],
        "mission_id": mission["mission_id"],
        "source_review_sha256": central["source_review_sha256"],
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "production": False,
        "model_calls": 0,
        "state_written": False,
    }
    if mission["owner"] != "trainer" or mission["objective"] not in SUPPORTED:
        return {**base, "status": "deferred", "reason": "different_mission_required"}
    exposed = {
        text.casefold()
        for _, question, answer, _ in (*HELD_OUT, *CASES)
        for text in (question, answer)
    }
    if any(
        text.casefold() in exposed
        for question, answer, _ in EXAMPLES
        for text in (question, answer)
    ):
        raise ValueError("formation examples overlap evaluation")
    candidates = []
    for method, kind, budget in METHODS:
        body = {
            "method": method,
            "kind": kind,
            "max_model_tokens_per_case": budget,
            "examples": [list(row) for row in EXAMPLES]
            if kind == "model_context"
            else [],
            "procedure": [
                "normalize_case_and_accents",
                "normalize_punctuation_and_whitespace",
                "compare_complete_token_sequences",
            ]
            if kind != "model_context"
            else [],
            "acceptance": mission["acceptance"],
            "execution_authorized": False,
            "learning_admitted": False,
        }
        candidates.append({**body, "method_sha256": digest(body)})
    result = {
        **base,
        "status": "candidate_methods_ready",
        "methods": candidates,
        "comparison": {
            "control": "unchanged_baseline",
            "common_fresh_cases_required": True,
            "labels_hidden_from_candidate": True,
            "blind_independent_scoring_required": True,
            "separate_method_and_model_metrics": True,
            "retention_after_process_restart_required": True,
            "previous_cases_for_diagnostics_only": True,
            "winner_selected": False,
        },
        "next_stage": "creator_capability_review",
    }
    return {**result, "formation_sha256": digest(result)}


if __name__ == "__main__":
    result = prepare(_load(sys.argv[1]), _load(sys.argv[2]), sys.argv[3])
    print(json.dumps(result, sort_keys=True, allow_nan=False))
