"""Bounded candidate-only admission from local resident evidence."""

from pv31_independent_review import digest
from pv31_native_curriculum import turn_lease
from pv32_candidate_memory import fuse, store
from pv33_activity_gate import assess
from pv35_resident_central import direct
from pv35_resident_creator import review
from pv37_resident_review import reconstruct


def admit(directory, host, source_commit):
    base = {
        "scope": "pv37_resident_candidate_admission",
        "model_calls": 0,
        "learning_admitted": False,
        "promotion_allowed": False,
        "execution_authorized": False,
        "stable_memory_written": False,
        "registry_written": False,
        "production": False,
    }

    def stop(reason):
        return {**base, "status": "DEFERRED", "reason": reason}

    def permitted():
        return assess(host, "symbolic")["status"] == "REVIEW_READY"

    try:
        if not permitted():
            return stop("authority_or_resources")
        with turn_lease(directory):
            decision = direct(directory, host)
            if (
                decision["status"] != "candidate_ready"
                or decision["recovery_required"]
                or decision["selected_mission"]["owner"] != "independent_verification"
            ):
                return stop("central_review_required")
            evidence = reconstruct(directory, host, source_commit)
            curriculum, transfer = evidence["curriculum"], evidence["transfer"]
            record = fuse(curriculum, transfer, source_commit)
            creator = review(
                directory, directory, host, curriculum, transfer, source_commit
            )
            if (
                record["review_disposition"] != "candidate_for_governed_review"
                or creator["status"]
                not in ("candidate_reuse_ready", "proposal_review_ready")
                or creator["candidate_id"] != record["fusion_sha256"]
                or evidence["review"]["regression_ids"]
            ):
                return stop("governed_review_required")

            def fence():
                return permitted() and direct(directory, host) == decision

            if not fence():
                return stop("authority_or_evidence_changed")
            stored = store(
                directory, curriculum, transfer, source_commit, permitted=fence
            )
            return {
                **base,
                "status": stored["status"],
                "candidate_id": stored["candidate_id"],
                "central_mission_id": decision["selected_mission"]["mission_id"],
                "review_sha256": evidence["review"]["review_sha256"],
                "admission_sha256": digest([decision["mission_sha256"], record]),
                "source_commit_authenticated": False,
                "native_attestation_independent": False,
            }
    except Exception:  # noqa: BLE001 - never authorize from ambiguous evidence
        return stop("candidate_evidence_or_authority")
