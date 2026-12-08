"""Original Qualia routing and introspection over a verified lab mission."""

import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from metabolic_continuity import tick
from resident_mission import execute

from triade.core.crystal import Crystal
from triade.qualia.continuity import ContinuityEngine
from triade.qualia.contracts import NeuronExperience
from triade.qualia.fragmentation import FragmentationDetector
from triade.qualia.introspection import QualiaIntrospector
from triade.qualia.meaning import MeaningEngine
from triade.qualia.qualia_packet import (
    ContinuityChain,
    FragmentationReport,
    MeaningScore,
    build_qualia_packet,
)
from triade.qualia.router import QualiaRouter
from triade.qualia.state import compute_qualia_state
from triade.qualia.store import QualiaStore


def run(cache, transport):
    with TemporaryDirectory(prefix="qualia-observation-", dir=cache) as folder:
        root = Path(folder)
        cycle = tick(root, transport)
        assert cycle["status"] == "PASS", cycle
        mission = execute(root, cycle["cycle_id"])
        assert mission["status"] == "PASS", mission
        return json.dumps(observe(root / "qualia.sqlite3", mission))


def observe(db, mission):
    # This is a functional observation, not a claim of subjective feeling.
    ref = "sha256:" + mission["artifact_sha256"]
    exp = NeuronExperience(
        run_id=mission["task_id"],
        neuron_type="maintenance_observation",
        source_type="runtime",
        source="metabolic_ledger",
        mission="Verificar integridad del registro metabólico",
        observation="La misión de verificación SQLite produjo evidencia.",
        extracted_pattern="La finalización requiere un artefacto verificable.",
        confidence=0.7,
        usefulness=0.6,
        evidence_refs=[ref],
    )
    store = QualiaStore(db)
    bundle = QualiaRouter().route(exp)
    refs = store.persist_bundle(bundle)
    assert bundle.learning_candidate is None
    assert bundle.central_packet.status == "hypothesis"
    assert bundle.storage_packet.promotion_status == "candidate"
    state = compute_qualia_state(
        exp.run_id,
        store.list_signals(exp.run_id),
        store.list_experiences(exp.run_id),
    )
    store.store_state(state)
    reopened = QualiaStore(db)
    experiences = reopened.list_experiences(exp.run_id)
    reflection = QualiaIntrospector().reflect(
        run_id=exp.run_id, state=state, experiences=experiences
    )
    meaning = MeaningEngine().score(experience=exp, state=state)
    fragmentation = FragmentationDetector().detect(experiences=experiences, state=state)
    assert reopened.doctor()["status"] == "ok"
    assert all(count == 1 for count in reopened.counts(exp.run_id).values())
    assert experiences[0]["evidence_refs"] == [ref]
    assert reflection.status == "hypothesis"
    assert reflection.evidence_refs == [ref] and reflection.self_questions
    assert 0 <= meaning["composite"] <= 1
    assert 0 <= fragmentation["coherence_score"] <= 1
    assert reopened.latest_state(exp.run_id)["run_id"] == exp.run_id
    assert len(refs) == 4
    continuity = ContinuityEngine(db)
    chain = continuity.build_chain(packet_id="", run_id=exp.run_id)
    packet = build_qualia_packet(
        run_id=exp.run_id,
        experience=exp.to_dict(),
        continuity=ContinuityChain(**chain),
        meaning=MeaningScore(**meaning),
        fragmentation=FragmentationReport(**fragmentation),
        confidence=exp.confidence,
        metadata={"signal": bundle.signal.to_dict(), "state": state.to_dict()},
    )
    crystal = Crystal().regulate_from_packet(packet)
    anchor = continuity.anchor(
        packet_id=packet.id,
        run_id=exp.run_id,
        chain_id=chain["chain_id"],
        summary_hash=sha256(exp.observation.encode("utf-8")).hexdigest(),
    )
    recovered = ContinuityEngine(db).get_history(packet_id=packet.id)
    assert recovered == [anchor.to_dict()]
    return {
        "status": "PASS",
        "scope": "original_qualia_observation_components",
        "evidence_ref": ref,
        "persisted_components": 5,
        "introspection_questions": reflection.self_questions,
        "meaning": meaning,
        "fragmentation": fragmentation,
        "state": state.to_dict(),
        "crystal_preview": {
            "q_crystal": crystal.q_crystal,
            "phi_memory": crystal.ethics_vector["phi_memory"],
            "chain_depth": crystal.ethics_vector["chain_depth"],
            "packet_id": packet.id,
            "anchor_recovered": True,
            "identity_updated": False,
            "cross_task_continuity": False,
        },
        "full_qualia_bus": False,
        "full_life_pulse": False,
        "learning_ingested": False,
        "stable_promotion": False,
    }
