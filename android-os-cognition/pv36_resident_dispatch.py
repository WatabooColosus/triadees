"""Central-controlled bounded education turn under the existing native host."""

import json

from pv33_activity_gate import assess
from pv33_resident_education_turn import ResidentEducationTurn
from pv34_curriculum_recovery import ACKNOWLEDGMENT, resolve
from pv35_resident_central import direct
from pv35_resident_crystal import consolidate
from pv36_resident_feedback import evidence_key, interpret, reusable
from pv36_resident_specialists import specialize
from pv37_candidate_admission import admit
from pv37_resident_transfer import acquire, progress


def dispatch(
    directory, host, previous_feedback=None, source_commit=None, *, prospective=False
):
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
                # Explicit session authorization, exact durable intent, and one
                # recovery receipt per index. Never generate in the review turn.
                if (
                    selected["owner"] != "governance"
                    or selected["objective"] != "review_uncertain_turn"
                    or not getattr(host, "recoveryAllowed", lambda: False)()
                    or int(host.getCalls()) != 0
                    or direct(directory, host) != decision
                    or assess(host, "symbolic")["status"] != "REVIEW_READY"
                ):
                    return paused("central_review_required", mission)
                receipt = resolve(
                    directory, host, decision["pending_intent_sha256"], ACKNOWLEDGMENT
                )
                return {
                    **paused(receipt.get("reason", "retry_reviewed"), mission),
                    "status": receipt["status"],
                    "recovery": receipt,
                }
            if selected["owner"] in ("trainer", "independent_verification"):
                key = evidence_key(directory, decision)
                if reusable(previous_feedback, key):
                    if (
                        prospective is True
                        and selected["owner"] == "independent_verification"
                        and previous_feedback["need"]
                        == "prospective_comparison_and_retention"
                    ):
                        from pv48_prospective_review import resident_review

                        feedback, reused = resident_review(
                            directory, host, decision, previous_feedback, key
                        )
                        return {
                            **paused(
                                "prospective_symbolic_review_complete", mission
                            ),
                            "status": "OBSERVED",
                            "feedback": feedback,
                            "diagnostic_reused": reused,
                        }
                    return {
                        **paused("feedback_waiting_review", mission),
                        "feedback": previous_feedback,
                        "diagnostic_reused": True,
                    }
                specialist = specialize(directory, host, decision)
                if (
                    source_commit is not None
                    and selected["owner"] == "independent_verification"
                    and specialist["reason"] == "candidate_evidence_required"
                ):
                    state = progress(directory, host, decision)
                    if state["status"] == "BLOCKED":
                        return {
                            **paused("uncertain_transfer_intent", mission),
                            "transfer": state,
                        }
                    if state["status"] == "COMPLETE":
                        admitted = admit(directory, host, source_commit)
                        return {
                            **paused(
                                admitted.get("reason", "candidate_reviewed"), mission
                            ),
                            "status": admitted["status"],
                            "candidate_admission": admitted,
                            "transfer": state,
                        }
                    measured = acquire(directory, host)
                    return {
                        **paused(measured["reason"], mission),
                        "status": measured["status"],
                        "model_calls": measured["model_calls"],
                        "transfer": {
                            **state,
                            "status": measured["status"],
                            "completed": measured.get("completed", state["completed"]),
                        },
                    }
                feedback = None
                if (
                    specialist["status"] == "OBSERVED"
                    and key == evidence_key(directory, decision)
                    and direct(directory, host) == decision
                    and assess(host, "symbolic")["status"] == "REVIEW_READY"
                ):
                    candidate_id = specialist["candidate_id"]
                    crystal = consolidate(directory, directory, host, candidate_id)
                    # The consolidation transaction already reconstructs and checks
                    # the complete record. A second reconstruction here adds no proof.
                    if (
                        crystal["formation_sha256"] != specialist["formation_sha256"]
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


def dispatch_json(
    directory, host, previous_feedback="null", source_commit=None, prospective=False
):
    previous = json.loads(str(previous_feedback))
    return json.dumps(
        dispatch(
            str(directory), host, previous, source_commit, prospective=prospective
        ),
        sort_keys=True,
        allow_nan=False,
    )
