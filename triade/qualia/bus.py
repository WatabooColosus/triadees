"""QualiaBus: publicación, ruteo, persistencia, introspección y aprendizaje controlado."""

from __future__ import annotations

from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Any

from triade.db import sqlite3

from .continuity import ContinuityEngine
from .contracts import NeuronExperience, QualiaState
from .fragmentation import FragmentationDetector
from .introspection import IntrospectionReport, QualiaIntrospector
from .meaning import MeaningEngine
from .qualia_packet import (
    ContinuityChain,
    FragmentationReport,
    MeaningScore,
    QualiaPacket,
    build_qualia_packet,
)
from .reports import build_qualia_report
from .router import QualiaBundle, QualiaRouter
from .state import compute_qualia_state
from .store import QualiaStore

if TYPE_CHECKING:
    from triade.learning.pipeline import LearningPipeline


class QualiaBus:
    def __init__(
        self,
        db_path: str | Path = "triade/memory/triade.db",
        store: QualiaStore | None = None,
        router: QualiaRouter | None = None,
        learning_pipeline: LearningPipeline | None = None,
        introspector: QualiaIntrospector | None = None,
        continuity: ContinuityEngine | None = None,
        meaning: MeaningEngine | None = None,
        fragmentation: FragmentationDetector | None = None,
        *,
        allow_learning: bool = True,
        archive_packets: bool = False,
    ) -> None:
        self.db_path = Path(db_path)
        self.store = store or QualiaStore(db_path=self.db_path)
        self.router = router or QualiaRouter()
        self.learning_pipeline = learning_pipeline
        self._allow_learning = allow_learning
        self._archive_packets = archive_packets
        self.introspector = introspector or QualiaIntrospector()
        self.continuity = continuity or ContinuityEngine(db_path=db_path)
        self.meaning = meaning or MeaningEngine()
        self.fragmentation = fragmentation or FragmentationDetector()

    def publish_experience(
        self, experience: NeuronExperience, *, ingest_learning: bool = True
    ) -> dict[str, Any]:
        if ingest_learning and not self._allow_learning:
            raise PermissionError("Qualia learning is disabled")
        bundle = self.router.route(experience)
        persisted = self.persist_bundle(bundle)
        learning_result = (
            self.route_to_learning(experience) if ingest_learning else None
        )
        state = self.compute_state(experience.run_id)
        introspection = self.introspect(experience.run_id, state=state)

        meaning_score = self.meaning.score(experience=experience, state=state)
        stored_experiences: list[NeuronExperience | dict[str, Any]] = list(
            self.store.list_experiences(run_id=experience.run_id, limit=50)
        )
        frag = self.fragmentation.detect(
            experiences=stored_experiences,
            state=state,
        )

        return {
            "status": "ok",
            "bundle": bundle.to_dict(),
            "persisted": persisted,
            "learning": learning_result,
            "state": state.to_dict(),
            "introspection": introspection.to_dict(),
            "meaning": meaning_score,
            "fragmentation": frag,
        }

    def publish_qualia_packet(
        self,
        experience: NeuronExperience,
        *,
        parent_packet_id: str = "",
        parent_run_id: str = "",
        mission_context: str = "",
        ingest_learning: bool = True,
    ) -> QualiaPacket:
        """Publica una experiencia completa como QualiaPacket unificado.

        Flujo:
        1. Route experience -> bundle
        2. Persist bundle
        3. Compute state + continuity + meaning + fragmentation
        4. Build QualiaPacket
        5. Anchor continuity with QualiaPacket's own ID
        6. Return
        """
        if ingest_learning and not self._allow_learning:
            raise PermissionError("Qualia learning is disabled")
        atomic = self._archive_packets and not ingest_learning
        if atomic:
            continuity_path = self.continuity._db_path
            if (
                not continuity_path
                or Path(continuity_path).resolve() != self.db_path.resolve()
                or self.store.db_path.resolve() != self.db_path.resolve()
            ):
                raise ValueError("atomic Qualia observation requires one database")
        with self.store._connect() if atomic else nullcontext(None) as connection:
            if connection is not None:
                connection.execute("BEGIN IMMEDIATE")
            return self._publish_packet(
                experience,
                parent_packet_id=parent_packet_id,
                parent_run_id=parent_run_id,
                mission_context=mission_context,
                ingest_learning=ingest_learning,
                connection=connection,
            )

    def _publish_packet(
        self,
        experience: NeuronExperience,
        *,
        parent_packet_id: str,
        parent_run_id: str,
        mission_context: str,
        ingest_learning: bool,
        connection: sqlite3.Connection | None,
    ) -> QualiaPacket:
        chain = self.continuity.build_chain(
            packet_id="",  # placeholder, real ID set after packet creation
            parent_packet_id=parent_packet_id,
            parent_run_id=parent_run_id,
            run_id=experience.run_id,
        )

        bundle = self.router.route(experience)
        if connection is None:
            self.persist_bundle(bundle)
        else:
            self.store.persist_bundle(bundle, connection=connection)

        if ingest_learning:
            self.route_to_learning(experience)

        if connection is None:
            state = self.compute_state(experience.run_id)
        else:
            state = compute_qualia_state(
                experience.run_id,
                signals=self.store.list_signals(
                    run_id=experience.run_id, limit=200, connection=connection
                ),
                experiences=self.store.list_experiences(
                    run_id=experience.run_id, limit=200, connection=connection
                ),
            )
            self.store.store_state(state, connection=connection)

        meaning_score = self.meaning.score(
            experience=experience,
            state=state,
            mission_context=mission_context,
        )

        recent: list[NeuronExperience | dict[str, Any]] = list(
            self.store.list_experiences(
                run_id=experience.run_id, limit=50, connection=connection
            )
        )
        frag = self.fragmentation.detect(experiences=recent, state=state)

        packet = build_qualia_packet(
            run_id=experience.run_id,
            experience=bundle.experience.to_dict(),
            continuity=ContinuityChain(**chain),
            meaning=MeaningScore(**meaning_score),
            fragmentation=FragmentationReport(**frag),
            confidence=experience.confidence,
            metadata={
                "signal": bundle.signal.to_dict(),
                "state": state.to_dict(),
                "central_packet": bundle.central_packet.to_dict(),
                "storage_packet": bundle.storage_packet.to_dict(),
            },
        )

        self.continuity.anchor(
            packet_id=packet.id,
            run_id=experience.run_id,
            chain_id=chain["chain_id"],
            parent_packet_id=parent_packet_id,
            summary_hash=sha256(experience.observation.encode("utf-8")).hexdigest(),
            **({"packet": packet} if self._archive_packets else {}),
            **({"connection": connection} if connection is not None else {}),
        )

        return packet

    def introspect_packet(self, packet: QualiaPacket) -> IntrospectionReport:
        """Introspección específica sobre un QualiaPacket."""
        state = self.compute_state(packet.run_id)
        experience = packet.experience
        return self.introspector.reflect(
            run_id=packet.run_id,
            state=state,
            experiences=[experience] if experience else [],
        )

    def route_to_hypothalamus(self, experience: NeuronExperience) -> dict[str, Any]:
        return self.router.to_signal(experience).to_dict()

    def route_to_central(self, experience: NeuronExperience) -> dict[str, Any]:
        return self.router.to_central_packet(experience).to_dict()

    def route_to_storage(self, experience: NeuronExperience) -> dict[str, Any]:
        return self.router.to_storage_packet(experience).to_dict()

    def route_to_learning(self, experience: NeuronExperience) -> dict[str, Any] | None:
        if not self._allow_learning:
            raise PermissionError("Qualia learning is disabled")
        candidate = self.router.to_learning_candidate(experience)
        if not candidate:
            return None
        source_ref = candidate.get("source_ref", "")
        pipe = self.learning_pipeline
        if pipe is None:
            from triade.learning.pipeline import LearningPipeline

            pipe = LearningPipeline(db_path=self.db_path)
        if source_ref:
            existing = pipe.list_candidates(status="candidate", limit=200)
            for row in existing:
                if row.get("source_ref") == source_ref:
                    row.setdefault(
                        "qualia_evidence_refs", candidate.get("evidence_refs", [])
                    )
                    row["deduplicated"] = True
                    return row
        payload = dict(candidate)
        payload.pop("evidence_refs", None)
        result = pipe.ingest(**payload)
        result.setdefault("qualia_evidence_refs", candidate.get("evidence_refs", []))
        return result

    def compute_state(self, run_id: str) -> QualiaState:
        signals = self.store.list_signals(run_id=run_id, limit=200)
        experiences = self.store.list_experiences(run_id=run_id, limit=200)
        state = compute_qualia_state(run_id, signals=signals, experiences=experiences)
        self.store.store_state(state)
        return state

    def introspect(
        self, run_id: str, *, state: QualiaState | None = None
    ) -> IntrospectionReport:
        """Interpreta el flujo Qualia sin promover conclusiones a memoria estable."""
        current_state = state or self.compute_state(run_id)
        experiences = self.store.list_experiences(run_id=run_id, limit=200)
        return self.introspector.reflect(
            run_id=run_id,
            state=current_state,
            experiences=experiences,
        )

    def persist_bundle(self, bundle: QualiaBundle) -> dict[str, Any]:
        return self.store.persist_bundle(bundle)

    def report(self, run_id: str | None = None) -> dict[str, Any]:
        report = build_qualia_report(self.store, run_id=run_id)
        if run_id:
            report["introspection"] = self.introspect(run_id).to_dict()
        return report
