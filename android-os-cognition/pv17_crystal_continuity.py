"""Isolated Qualia persistence and canonical Crystal regulation experiment."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from pv16_language_candidate import Evidence
from pv16_ontology_candidate import Rule
from pv16_qualia_candidate import observe
from teaching_receipt_candidate import digest

from triade.core.contracts import MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.qualia.contracts import NeuronExperience
from triade.qualia.router import QualiaRouter
from triade.qualia.store import QualiaStore


def experiment(
    signals: SignalPacket,
    memory: MemoryPacket,
    rule: Rule,
    *,
    subject: str,
    evidence: tuple[Evidence, ...],
) -> dict:
    """Persist a candidate in disposable storage and recover it before regulation."""
    if not signals.run_id or signals.run_id != memory.run_id:
        raise ValueError("cross-run memory")
    result = observe(rule, run_id=signals.run_id, subject=subject, evidence=evidence)
    experience = NeuronExperience(**result["qualia"]["experience"])
    bundle = QualiaRouter().route(experience)
    baseline = Crystal().regulate(signals, memory)
    with TemporaryDirectory(prefix="pv17-qualia-") as root:
        db = Path(root) / "experiment.db"
        store = QualiaStore(db_path=db)
        persisted = store.persist_bundle(bundle)
        recovered = QualiaStore(db_path=db)
        rows = recovered.list_storage_packets(run_id=signals.run_id)
        packets = recovered.list_central_packets(run_id=signals.run_id)
        observations = recovered.list_experiences(run_id=signals.run_id)
        if len(rows) != 1 or len(packets) != 1 or len(observations) != 1:
            raise RuntimeError("incomplete recovery")
        storage = rows[0]
        central = packets[0]
        if (
            storage["id"] != persisted["storage_packet_id"]
            or storage["content_hash"] != bundle.storage_packet.content_hash
            or storage["content"] != bundle.storage_packet.content
            or storage["verification_status"] != "unverified"
            or storage["promotion_status"] != "candidate"
            or central["status"] != "hypothesis"
            or central["validation_need"] != "verify_before_use"
            or observations[0]["evidence_refs"] != experience.evidence_refs
        ):
            raise RuntimeError("candidate recovery mismatch")
        # The hypothesis is never added to trusted semantic matches or confidence.
        regulated = Crystal().regulate(signals, memory)
        if regulated.q_crystal != baseline.q_crystal:
            raise RuntimeError("unverified observation altered Crystal")
        return {
            "status": result["ontology"]["status"],
            "storage_candidate": storage,
            "central_hypothesis": central,
            "recovery_digest": digest([storage, central, observations[0]]),
            "crystal_before": baseline.q_crystal,
            "crystal_after": regulated.q_crystal,
            "memory_confidence": memory.confidence,
            "temporary_storage_verified": True,
            "stable_memory_written": False,
            "production_activated": False,
        }
