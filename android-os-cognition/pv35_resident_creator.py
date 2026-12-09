"""Evidence-bound capability reuse review; no registry mutation or activation."""

from pv31_independent_review import digest
from pv32_candidate_memory import _path, find, fuse
from pv32_specialized_creator import CAPABILITY, propose
from pv33_activity_gate import assess
from pv35_resident_central import direct
from pv35_resident_qualia import observe


def review(
    directory, candidates, host, curriculum=None, transfer=None, source_commit=None
):
    base = {
        "scope": "pv35_resident_creator_review",
        "creator": "creator",
        "model_calls": 0,
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "registry_written": False,
        "production": False,
    }

    def stop(status, reason):
        return {**base, "status": status, "reason": reason}

    try:
        central = direct(directory, host)
        if central["status"] != "candidate_ready":
            return stop(central["status"], central["reason"])
        mission = central["selected_mission"]
        if central["recovery_required"]:
            return stop("BLOCKED", "recovery_precedes_creation")
        if mission["owner"] != "independent_verification":
            return stop("DEFERRED", "resident_mission_precedes_creation")
        if curriculum is None or transfer is None or source_commit is None:
            return stop("DEFERRED", "independent_review_evidence_required")
        hypothesis = observe(directory, host)
        if (
            hypothesis["status"] != "hypothesis_ready"
            or hypothesis["hypothesis_sha256"] != mission["hypothesis_sha256"]
            or hypothesis["observation"]["completed"] != 24
            or hypothesis["observation"]["receipts_sha256"]
            != digest(curriculum["receipts"])
        ):
            return stop("BLOCKED", "resident_evidence_mismatch")
        if assess(host, "symbolic")["status"] != "REVIEW_READY":
            return stop("DEFERRED", "resource_or_authority")
        proposal = propose(curriculum, transfer, source_commit)
        if proposal["status"] != "candidate_ready":
            return stop("DEFERRED", "formation_review_required")
        expected = fuse(curriculum, transfer, source_commit)
        if expected["review_disposition"] != "candidate_for_governed_review":
            return stop("BLOCKED", "candidate_disposition")
        path = _path(candidates)
        existing = find(candidates, CAPABILITY) if path.exists() else []
        matched = [record for record in existing if record == expected]
        if len(matched) > 1:
            return stop("BLOCKED", "duplicate_candidate")
        if (
            assess(host, "symbolic")["status"] != "REVIEW_READY"
            or direct(directory, host) != central
        ):
            return stop("BLOCKED", "authority_or_evidence_changed")
        result = {
            **base,
            "status": "candidate_reuse_ready" if matched else "proposal_review_ready",
            "central_mission_id": mission["mission_id"],
            "observation_sha256": hypothesis["observation_sha256"],
            "capability": CAPABILITY,
            "candidate_id": expected["fusion_sha256"],
            "implementation_sha256": proposal["implementation_sha256"],
            "proposal_sha256": proposal["candidate_sha256"],
            "existing_implementation_reused": True,
            "stored_candidate_reused": bool(matched),
            "new_neuron_created": False,
            "source_commit_authenticated": False,
            "independent_native_attestation": False,
            "next_stage": "governed_formation_review",
        }
        return {**result, "creator_review_sha256": digest(result)}
    except Exception:  # noqa: BLE001 - fail closed at the evidence boundary
        return stop("BLOCKED", "host_or_evidence")
