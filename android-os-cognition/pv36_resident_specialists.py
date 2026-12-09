"""Read-only specialist dispatch from the resident Central, never promotion."""

from pv32_candidate_memory import _path, recover
from pv32_specialized_creator import CAPABILITY
from pv33_activity_gate import assess
from pv35_resident_central import direct
from pv35_resident_creator import review
from pv35_resident_formation import compare

from triade.db import sqlite3


def specialize(directory, host, decision):
    base = {
        "status": "DEFERRED",
        "model_calls": 0,
        "specialist_dispatched": False,
        "learning_admitted": False,
        "production": False,
    }

    def stop(reason):
        return {**base, "reason": reason}

    stage = "authority"
    try:
        if (
            assess(host, "symbolic")["status"] != "REVIEW_READY"
            or direct(directory, host) != decision
            or decision["status"] != "candidate_ready"
            or decision["recovery_required"]
        ):
            return stop("central_or_authority")
        mission = decision["selected_mission"]
        if mission["owner"] == "trainer":
            return stop("independent_answer_contract_review_required")
        if mission["owner"] != "independent_verification":
            return stop("unsupported_specialist_mission")
        # No evidence import, registry mutation, or DB creation in this pulse.
        stage = "candidate_path"
        path = _path(directory)
        if not path.exists():
            return stop("candidate_evidence_required")
        stage = "candidate_index"
        with sqlite3.connect(
            path.as_uri() + "?mode=ro", uri=True, timeout=0.25
        ) as conn:
            conn.execute("BEGIN")
            ids = conn.execute(
                "SELECT candidate_id FROM pv32_candidates WHERE capability=? "
                "ORDER BY candidate_id LIMIT 2",
                (CAPABILITY,),
            ).fetchall()
        if not ids:
            return stop("candidate_evidence_required")
        if len(ids) != 1:
            return stop("candidate_selection_required")
        stage = "candidate_provenance"
        record, curriculum, transfer = recover(directory, ids[0][0])
        source = record["source_commit_claimed"]
        stage = "creator_review"
        creator = review(directory, directory, host, curriculum, transfer, source)
        if creator["status"] != "candidate_reuse_ready":
            return stop("creator_review_required")
        stage = "formation_review"
        formation = compare(directory, directory, host, curriculum, transfer, source)
        if (
            formation["status"] != "diagnostic_ready"
            or formation["creator_review_sha256"] != creator["creator_review_sha256"]
            or formation["candidate_id"] != record["fusion_sha256"]
            or assess(host, "symbolic")["status"] != "REVIEW_READY"
            or direct(directory, host) != decision
        ):
            return stop("formation_review_required")
        return {
            **base,
            "status": "OBSERVED",
            "reason": "retrospective_specialist_review",
            "specialist_dispatched": True,
            "candidate_id": record["fusion_sha256"],
            "creator_review_sha256": creator["creator_review_sha256"],
            "formation_sha256": formation["formation_sha256"],
            "historical_model_correct": formation["historical_model_correct"],
            "symbolic_correct": formation["symbolic_correct"],
            "total": formation["total"],
            "prospective_evaluation_required": True,
        }
    except Exception as exc:  # noqa: BLE001 - do not use unverified candidates
        return {
            **stop("specialist_evidence_unavailable"),
            "failure_stage": stage,
            "failure_type": type(exc).__name__,
        }
