"""F1.6.4b: explicit candidate recovery from isolated canonical Bodega."""

from hashlib import sha256

from f1_education_cohort_review import MODEL_SHA, digest
from f1_education_qualia_probe import SOURCE_RUN, archive
from f1_education_recall_review import NATIVE_SHA
from f1_education_remediation import LESSON
from f1_remediation_pilot import review

from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.core.crystal import Crystal
from triade.qualia.continuity import ContinuityEngine
from triade.qualia.store import QualiaStore

SCOPE = "isolated_receipt_binding_review"


def recover(db, anchor, source, native, *, scope, model_sha, permitted):
    base = {
        "status": "BLOCKED",
        "execution_authorized": False,
        "promotion_allowed": False,
        "production": False,
    }
    if (
        permitted is not True
        or scope != SCOPE
        or model_sha != MODEL_SHA
        or digest(native) != NATIVE_SHA
    ):
        return base
    result = review(source, native)
    if not result["assistance_improved"] or result["retention_rubric_passed"]:
        return base
    try:
        packet = ContinuityEngine(db).restore_packet(anchor["packet_id"])
        expected_run = f"f1-education-{SOURCE_RUN}"
        if (
            packet.run_id != expected_run
            or packet.experience["evidence_refs"] != ["sha256:" + NATIVE_SHA]
            or packet.experience["proposed_learning"] != LESSON
            or packet.metadata["central_packet"] != anchor["central_candidate"]
            or packet.metadata["storage_packet"] != anchor["storage_candidate"]
        ):
            return base
        bodega = Bodega(db)
        experiences = bodega.list_qualia_experiences(expected_run, limit=2)
        rows = QualiaStore(db).list_storage_packets(expected_run, limit=2)
        if len(experiences) != 1 or len(rows) != 1:
            return base
        stored = rows[0]
        candidate = packet.metadata["storage_packet"]
        if (
            experiences[0]["id"] != packet.experience["id"]
            or experiences[0]["evidence_refs"] != ["sha256:" + NATIVE_SHA]
            or any(stored.get(k) != v for k, v in candidate.items())
            or stored["promotion_status"] != "candidate"
            or stored["verification_status"] != "unverified"
            or sha256(stored["content"].encode()).hexdigest() != stored["content_hash"]
            or LESSON not in stored["content"]
        ):
            return base
    except (ValueError, KeyError, OSError, TypeError):
        return base
    return {
        **base,
        "status": "CANDIDATE_REVIEW",
        "lesson": LESSON,
        "storage_id": stored["id"],
        "source_sha256": NATIVE_SHA,
        "requires_governed_context_admission": True,
        "semantic_influence_allowed": False,
        "weights_updated": False,
        "learning_demonstrated": False,
    }


def exercise(db, source, native):
    anchor = archive(db, source, native)
    bodega = Bodega(db)
    packet = ContinuityEngine(db).restore_packet(anchor["packet_id"])
    bodega.create_run(
        InputPacket(
            "Revisión educativa aislada",
            source="education_lab",
            run_id=packet.run_id,
        )
    )
    crystal = Crystal().regulate_from_packet(packet)
    bodega.store_crystal(crystal)
    reopened = Bodega(db)
    states = reopened.list_recent_crystals(limit=2)
    assert len(states) == 1 and states[0]["run_id"] == packet.run_id
    assert states[0]["q_crystal"] == crystal.q_crystal
    # Ordinary recall must not admit this unverified candidate.
    memory = reopened.recall(InputPacket("receipt_bound recibo misión evidencia"))
    assert not memory.semantic_matches and not memory.episodic_matches
    args = {"scope": SCOPE, "model_sha": MODEL_SHA, "permitted": True}
    recovered = recover(db, anchor, source, native, **args)
    assert recovered["status"] == "CANDIDATE_REVIEW"
    for patch in (
        {"permitted": False},
        {"scope": "unrelated_chat"},
        {"model_sha": "0" * 64},
    ):
        denied = recover(db, anchor, source, native, **{**args, **patch})
        assert denied["status"] == "BLOCKED" and "lesson" not in denied
    return {
        "status": "PASS",
        "scope": SCOPE,
        "bodega_connected": True,
        "crystal_reopened": True,
        "candidate_recovered": recovered,
        "ordinary_recall_excluded": True,
        "denied_cases": 3,
        "stable_memory_written": False,
        "native_context_injected": False,
        "production": False,
        "anchor": anchor,
    }
