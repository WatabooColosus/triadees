"""Matched retrospective diagnostic and preregistered prospective evaluation."""

from echo_evaluation import HELD_OUT
from mobile_cycle import is_response_echo
from pv31_independent_review import digest
from pv31_transfer_evaluation import CASES, _normalized
from pv31_transfer_review import verify
from pv32_adaptive_formation import EXAMPLES
from pv32_retention import CASES_NEW
from pv33_activity_gate import assess
from pv35_resident_creator import review

FRESH = (
    ("f01", "¿Dónde está el faro?", "donde esta el faro", True),
    ("f02", "Revisión técnica", "REVISION TECNICA!", True),
    ("f03", "Canal: 37", "canal 37", True),
    ("f04", "Río tranquilo", "rio   tranquilo", True),
    ("f05", "Lista de envío", "lista de envio.", True),
    ("f06", "Fin-de-turno", "fin de turno", True),
    ("f07", "Luz verde", "Luz roja", False),
    ("f08", "Muestra 39", "Muestra 93", False),
    ("f09", "Sin alarma", "Con alarma", False),
    ("f10", "Abre la ventana", "Abre la ventana derecha", False),
    ("f11", "Norte sur", "sur norte", False),
    ("f12", "Lee el termómetro", "Marca veinte", False),
)


def manifest():
    prior = {
        (_normalized(q), _normalized(a))
        for _, q, a, _ in (*HELD_OUT, *CASES, *CASES_NEW)
    }
    prior.update((_normalized(q), _normalized(a)) for q, a, _ in EXAMPLES)
    pairs = [(_normalized(q), _normalized(a)) for _, q, a, _ in FRESH]
    if len(set(pairs)) != len(FRESH) or any(pair in prior for pair in pairs):
        raise ValueError("prospective cohort overlap")
    body = {
        "scope": "pv35_prospective_formation_protocol",
        "cases": [list(row) for row in FRESH],
        "methods": ["unchanged_model", "contrastive_context", "symbolic_candidate"],
        "common_inputs_required": True,
        "labels_withheld_from_execution": True,
        "independent_scoring_required": True,
        "restart_retest_required": True,
        "max_model_tokens_per_case": 8,
        "winner_selected": False,
    }
    return {**body, "manifest_sha256": digest(body)}


def compare(directory, candidates, host, curriculum, transfer, source_commit):
    base = {
        "scope": "pv35_resident_formation_diagnostic",
        "owner": "trainer",
        "model_calls": 0,
        "production": False,
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "state_written": False,
    }

    def stop(status, reason):
        return {**base, "status": status, "reason": reason}

    try:
        creator = review(
            directory, candidates, host, curriculum, transfer, source_commit
        )
        if creator["status"] not in (
            "candidate_reuse_ready",
            "proposal_review_ready",
        ):
            return stop(creator["status"], creator["reason"])
        if assess(host, "symbolic")["status"] != "REVIEW_READY":
            return stop("DEFERRED", "resource_or_authority")
        native = verify(transfer)
        rows = []
        for case, outcome in zip(CASES, native["outcomes"], strict=True):
            case_id, question, answer, expected = case
            if outcome["case_id"] != case_id:
                raise ValueError("matched cohort identity")
            if assess(host, "symbolic")["status"] != "REVIEW_READY":
                return stop("DEFERRED", "resource_or_authority_changed")
            observed = is_response_echo(question, answer)
            if type(observed) is not bool:
                raise ValueError("invalid symbolic observation")
            rows.append(
                {
                    "case_id": case_id,
                    "input_sha256": digest([question, answer]),
                    "model_correct": outcome["passed"],
                    "symbolic_correct": observed is expected,
                }
            )
        if (
            review(directory, candidates, host, curriculum, transfer, source_commit)
            != creator
        ):
            return stop("BLOCKED", "creator_evidence_changed")
        result = {
            **base,
            "status": "diagnostic_ready",
            "creator_review_sha256": creator["creator_review_sha256"],
            "candidate_id": creator["candidate_id"],
            "cohort_kind": "retrospective_same_transfer_cases",
            "rows": rows,
            "total": len(rows),
            "historical_model_correct": sum(row["model_correct"] for row in rows),
            "symbolic_correct": sum(row["symbolic_correct"] for row in rows),
            "historical_model_calls": len(rows),
            "symbolic_model_calls": 0,
            "ram_or_energy_savings_measured": False,
            "causal_improvement_demonstrated": False,
            "prospective_protocol": manifest(),
            "winner_selected": False,
            "next_stage": "crystal_candidate_review",
        }
        return {**result, "formation_sha256": digest(result)}
    except Exception:  # noqa: BLE001 - evidence and host fail closed
        return stop("BLOCKED", "host_or_evidence")
