"""Original Qualia routing and introspection over a verified lab mission."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from metabolic_continuity import tick
from resident_mission import execute

from triade.qualia.contracts import NeuronExperience
from triade.qualia.fragmentation import FragmentationDetector
from triade.qualia.introspection import QualiaIntrospector
from triade.qualia.meaning import MeaningEngine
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
        store = QualiaStore(root / "qualia.sqlite3")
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
        reopened = QualiaStore(root / "qualia.sqlite3")
        experiences = reopened.list_experiences(exp.run_id)
        reflection = QualiaIntrospector().reflect(
            run_id=exp.run_id, state=state, experiences=experiences
        )
        meaning = MeaningEngine().score(experience=exp, state=state)
        fragmentation = FragmentationDetector().detect(
            experiences=experiences, state=state
        )
        assert reopened.doctor()["status"] == "ok"
        assert all(count == 1 for count in reopened.counts(exp.run_id).values())
        assert experiences[0]["evidence_refs"] == [ref]
        assert reflection.status == "hypothesis"
        assert reflection.evidence_refs == [ref] and reflection.self_questions
        assert 0 <= meaning["composite"] <= 1
        assert 0 <= fragmentation["coherence_score"] <= 1
        assert reopened.latest_state(exp.run_id)["run_id"] == exp.run_id
        assert len(refs) == 4
        return json.dumps(
            {
                "status": "PASS",
                "scope": "original_qualia_observation_components",
                "evidence_ref": ref,
                "persisted_components": 5,
                "introspection_questions": reflection.self_questions,
                "meaning": meaning,
                "fragmentation": fragmentation,
                "state": state.to_dict(),
                "full_qualia_bus": False,
                "full_life_pulse": False,
                "learning_ingested": False,
                "stable_promotion": False,
            }
        )
