"""Session-local Qualia feedback suppresses duplicate diagnostics, never grants work."""

from pv31_independent_review import digest
from pv32_candidate_memory import _path

from triade.qualia.contracts import NeuronExperience
from triade.qualia.router import QualiaRouter


def evidence_key(directory, decision):
    path = _path(directory)
    if not path.is_file():
        return None
    identity = []
    for suffix in ("", "-wal", "-shm", "-journal"):
        item = path.with_name(path.name + suffix)
        if item.exists():
            stat = item.stat()
            identity.append(
                [suffix, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]
            )
    return digest([decision["mission_sha256"], identity])


def interpret(specialist, key, crystal):
    if (
        specialist["status"] != "OBSERVED"
        or specialist["specialist_dispatched"] is not True
        or specialist["model_calls"] != 0
        or specialist["learning_admitted"] is not False
        or specialist["production"] is not False
        or key is None
        or crystal["candidate_id"] != specialist["candidate_id"]
        or crystal["status"] not in ("candidate_linked", "candidate_reused")
        or crystal["stable_memory_written"] is not False
        or crystal["learning_admitted"] is not False
        or crystal["promotion_allowed"] is not False
    ):
        raise ValueError("unverified specialist observation")
    need = "prospective_comparison_and_retention"
    if specialist["symbolic_correct"] != specialist["total"]:
        need = "review_symbolic_errors"
    evidence = digest(specialist)
    bundle = QualiaRouter().route(
        NeuronExperience(
            run_id="pv36-" + evidence,
            neuron_type="trainer",
            mission="review_specialized_capability",
            source="pv36_resident_feedback",
            source_type="isolated_education_evidence",
            observation=need,
            extracted_pattern=need,
            confidence=0.0,
            risk="medium",
            evidence_refs=["sha256:" + evidence],
        )
    )
    if (
        bundle.central_packet.status != "hypothesis"
        or bundle.central_packet.validation_need != "verify_before_use"
        or bundle.storage_packet.promotion_status != "candidate"
        or bundle.learning_candidate is not None
    ):
        raise ValueError("unexpected feedback admission")
    body = {
        "scope": "pv36_session_feedback",
        "evidence_key": key,
        "specialist_sha256": evidence,
        "candidate_id": crystal["candidate_id"],
        "crystal_sha256": crystal["crystal_sha256"],
        "need": need,
        "next_owner": "independent_verification",
        "execution_authorized": False,
        "learning_admitted": False,
        "production": False,
    }
    return {**body, "feedback_sha256": digest(body)}


def reusable(previous, key):
    # Cache is advisory: even a forged cache cannot enable any operation.
    if not isinstance(previous, dict) or key is None:
        return False
    body = {k: v for k, v in previous.items() if k != "feedback_sha256"}
    return (
        body.get("scope") == "pv36_session_feedback"
        and body.get("evidence_key") == key
        and body.get("execution_authorized") is False
        and body.get("learning_admitted") is False
        and body.get("production") is False
        and isinstance(body.get("crystal_sha256"), str)
        and len(body["crystal_sha256"]) == 64
        and body.get("need")
        in ("prospective_comparison_and_retention", "review_symbolic_errors")
        and previous.get("feedback_sha256") == digest(body)
    )
