"""F1.6.4a: archive a verified teaching observation, never a stable memory."""

from pathlib import Path

from f1_education_cohort_review import digest
from f1_education_remediation import LESSON
from f1_remediation_pilot import review

from triade.core.crystal import Crystal
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience

SOURCE_RUN = 48897437686
SOURCE_ARTIFACT = 16584435536
NATIVE_SHA = "c9ef63ec36ff8e1812fa84a0d6a214745118affa50240ec08c130e749032f087"


def archive(db, source, native):
    if digest(native) != NATIVE_SHA:
        raise ValueError("native evidence identity mismatch")
    result = review(source, native)
    if (
        result["assistance_improved"] is not True
        or result["assisted_rubric_passed"] is not True
        or result["retention_rubric_passed"] is not False
        or result["permanent_learning_demonstrated"] is not False
        or result["transient_assistance_ids"] != ["transfer-receipt"]
    ):
        raise ValueError("unsupported teaching outcome")
    db = Path(db)
    if db.exists() or db.is_symlink():
        raise FileExistsError("isolated observation already exists")
    ref = "sha256:" + NATIVE_SHA
    scores = result["scores"]
    observation = (
        f"Evaluación {scores['baseline']['correct']}/6; "
        f"asistencia {scores['assisted']['correct']}/6; "
        f"sin ayuda {scores['unassisted_repeat']['correct']}/6. "
        "La corrección desaparece al retirar la lección."
    )
    exp = NeuronExperience(
        run_id=f"f1-education-{SOURCE_RUN}",
        neuron_type="education_observation",
        source_type="runtime",
        source=f"android_ci:{SOURCE_RUN}:{SOURCE_ARTIFACT}",
        mission="Evaluar el refuerzo de vinculación de recibos.",
        observation=observation,
        extracted_pattern="Mejora contextual sin retención demostrada.",
        proposed_learning=LESSON,
        confidence=0.7,
        usefulness=0.6,
        evidence_refs=[ref],
    )
    bus = QualiaBus(db, allow_learning=False, archive_packets=True)
    packet = bus.publish_qualia_packet(exp, ingest_learning=False)
    reopened = QualiaBus(db, allow_learning=False, archive_packets=True)
    restored = reopened.continuity.restore_packet(packet.id)
    if restored.to_dict() != packet.to_dict():
        raise ValueError("archive roundtrip mismatch")
    central = restored.metadata["central_packet"]
    storage = restored.metadata["storage_packet"]
    if (
        restored.experience["evidence_refs"] != [ref]
        or central["status"] != "hypothesis"
        or central["validation_need"] != "verify_before_use"
        or storage["promotion_status"] != "candidate"
        or storage["verification_status"] != "unverified"
    ):
        raise ValueError("candidate scope mismatch")
    crystal = Crystal().regulate_from_packet(restored).to_dict()
    return {
        "status": "PASS",
        "scope": "isolated_education_qualia_crystal_observation",
        "source_run": SOURCE_RUN,
        "source_artifact": SOURCE_ARTIFACT,
        "source_evidence_sha256": NATIVE_SHA,
        "packet_id": restored.id,
        "archive_reopened": True,
        "central_candidate": central,
        "storage_candidate": storage,
        "crystal": crystal,
        "learning_ingested": False,
        "stable_memory_written": False,
        "bodega_connected": False,
        "execution_authorized": False,
        "production": False,
    }
