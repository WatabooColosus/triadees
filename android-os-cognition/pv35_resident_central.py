"""Central proposes bounded missions from freshly reconstructed resident evidence."""

from pv31_independent_review import digest
from pv32_central_mission import POLICY
from pv35_resident_qualia import observe

# Recovery always precedes measurement. Reuse the established answer-contract
# assignment instead of introducing a competing Central policy for that need.
ANSWER_CONTRACT = next(row for row in POLICY if row[0] == "improve_answer_contract")
RESIDENT_POLICY = (
    ("resolve_uncertain_turn", "governance", "review_uncertain_turn"),
    ANSWER_CONTRACT,
    ("complete_curriculum", "educator", "complete_existing_curriculum"),
    (
        "independent_curriculum_and_transfer_review",
        "independent_verification",
        "verify_curriculum_and_transfer",
    ),
)


def direct(directory, host):
    base = {
        "scope": "pv35_resident_central_proposal",
        "director": "central",
        "model_calls": 0,
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "state_written": False,
        "production": False,
    }

    def blocked(reason):
        return {**base, "status": "BLOCKED", "reason": reason}

    try:
        hypothesis = observe(directory, host)
        if hypothesis["status"] != "hypothesis_ready":
            return {
                **base,
                "status": hypothesis["status"],
                "reason": hypothesis["reason"],
            }
        observation = hypothesis["observation"]
        needs = observation["needs"]
        if (
            not needs
            or len(needs) != len(set(needs))
            or set(needs) - {row[0] for row in RESIDENT_POLICY}
            or hypothesis["learning_admitted"] is not False
            or hypothesis["execution_authorized"] is not False
        ):
            return blocked("invalid_hypothesis")
        missions = []
        for need, owner, objective in RESIDENT_POLICY:
            if need not in needs:
                continue
            acceptance = {
                "resolve_uncertain_turn": "explicit_governed_recovery_receipt",
                "improve_answer_contract": "independent_answer_contract_review",
                "complete_curriculum": "24_integrity_checked_receipts",
                "independent_curriculum_and_transfer_review": (
                    "independent_rescoring_and_fresh_transfer_evidence"
                ),
            }[need]
            body = {
                "need": need,
                "owner": owner,
                "objective": objective,
                "priority": len(missions) + 1,
                "acceptance": acceptance,
                "hypothesis_sha256": hypothesis["hypothesis_sha256"],
                "execution_authorized": False,
                "learning_admitted": False,
            }
            missions.append({**body, "mission_id": digest(body)})
        if host.allowed() is not True or host.foregroundPending() is not False:
            return blocked("authority_changed")
        result = {
            **base,
            "status": "candidate_ready",
            "selection_policy": "resident_evidence_precedence_v1",
            "observation_sha256": hypothesis["observation_sha256"],
            "selected_mission": missions[0],
            "deferred_missions": missions[1:],
            "curriculum_completed": observation["completed"],
            "recovery_required": observation["pending_intent_sha256"] is not None,
            "pending_intent_sha256": observation["pending_intent_sha256"],
        }
        return {**result, "mission_sha256": digest(result)}
    except Exception:  # noqa: BLE001 - no proposal from uncertain evidence
        return blocked("host_or_evidence")
