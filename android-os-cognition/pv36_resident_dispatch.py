"""Central-controlled bounded education turn under the existing native host."""

import json

from pv33_activity_gate import assess
from pv33_resident_education_turn import ResidentEducationTurn
from pv35_resident_central import direct
from pv35_resident_crystal import consolidate, restore
from pv36_resident_feedback import evidence_key, interpret, reusable
from pv36_resident_specialists import specialize


def dispatch(directory, host, previous_feedback=None):
    base = {
        "scope": "pv36_resident_dispatch",
        "director": "central",
        "production": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "full_worker_loop": False,
        "native_execution_attested": False,
    }

    def paused(reason, mission=None):
        return {
            **base,
            "status": "DEFERRED",
            "reason": reason,
            "model_calls": 0,
            "central_mission": mission,
            "education_dispatched": False,
        }

    try:
        if assess(host, "symbolic")["status"] != "REVIEW_READY":
            return paused("admission")
        decision = direct(directory, host)
        mission = None
        if decision["status"] == "candidate_ready":
            selected = decision["selected_mission"]
            mission = {
                "mission_id": selected["mission_id"],
                "owner": selected["owner"],
                "objective": selected["objective"],
            }
            if decision["recovery_required"]:
                return paused("central_review_required", mission)
            if selected["owner"] in ("trainer", "independent_verification"):
                key = evidence_key(directory, decision)
                if reusable(previous_feedback, key):
                    return {
                        **paused("feedback_waiting_review", mission),
                        "feedback": previous_feedback,
                        "diagnostic_reused": True,
                    }
                specialist = specialize(directory, host, decision)
                feedback = None
                if (
                    specialist["status"] == "OBSERVED"
                    and key == evidence_key(directory, decision)
                    and direct(directory, host) == decision
                    and assess(host, "symbolic")["status"] == "REVIEW_READY"
                ):
                    candidate_id = specialist["candidate_id"]
                    crystal = consolidate(directory, directory, host, candidate_id)
                    restored = restore(directory, directory, host, candidate_id)
                    if (
                        restored["formation_sha256"] != specialist["formation_sha256"]
                        or restored["crystal_sha256"] != crystal["crystal_sha256"]
                        or direct(directory, host) != decision
                        or assess(host, "symbolic")["status"] != "REVIEW_READY"
                    ):
                        return paused("crystal_or_authority_changed", mission)
                    # Consolidation changes the DB identity. Cache only the new key.
                    feedback = interpret(
                        specialist, evidence_key(directory, decision), crystal
                    )
                return {
                    **base,
                    "status": specialist["status"],
                    "reason": specialist["reason"],
                    "model_calls": 0,
                    "central_mission": mission,
                    "education_dispatched": False,
                    "specialist": specialist,
                    "feedback": feedback,
                    "diagnostic_reused": False,
                }
            if (
                selected["owner"] != "educator"
                or selected["objective"] != "complete_existing_curriculum"
            ):
                return paused("central_review_required", mission)
        elif (
            decision["status"] != "DEFERRED" or decision["reason"] != "no_measurements"
        ):
            return paused("central_evidence_unavailable")
        else:
            # Only the pre-existing fixed curriculum can bootstrap an empty store.
            mission = {"owner": "educator", "objective": "bootstrap_fixed_curriculum"}
        if assess(host, "education")["status"] != "REVIEW_READY":
            return paused("admission_changed", mission)
        if direct(directory, host) != decision:
            return paused("central_evidence_changed", mission)
    except Exception:  # noqa: BLE001 - no execution on ambiguous preflight
        return paused("preflight_unavailable")
    try:
        outcome = ResidentEducationTurn(directory).worker_turn(host)
        return {
            **outcome,
            **base,
            "central_mission": mission,
            "education_dispatched": True,
        }
    except Exception:  # noqa: BLE001 - do not retry uncertain dispatch
        return {
            **base,
            "status": "NOT_VERIFIED",
            "reason": "dispatch_uncertain",
            "model_calls": None,
            "education_dispatched": True,
            "central_mission": mission,
        }


def dispatch_json(directory, host, previous_feedback="null"):
    previous = json.loads(str(previous_feedback))
    return json.dumps(
        dispatch(str(directory), host, previous), sort_keys=True, allow_nan=False
    )
