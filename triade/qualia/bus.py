"""QualiaBus: publicación, ruteo, persistencia, introspección y aprendizaje controlado."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, Any

from triade.db import sqlite3

from .continuity import ContinuityEngine
from .contracts import NeuronExperience, QualiaState
from .fragmentation import FragmentationDetector
from .introspection import IntrospectionReport, QualiaIntrospector
from .meaning import MeaningEngine
from .publication_journal import record_publication
from .qualia_packet import (
    ContinuityChain,
    EvidenceVector,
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
        allow_default_learning_pipeline: bool = True,
    ) -> None:
        if type(allow_default_learning_pipeline) is not bool:
            raise TypeError("explicit learning backend policy required")
        self.db_path = Path(db_path)
        self.store = store or QualiaStore(db_path=self.db_path)
        self.router = router or QualiaRouter()
        self.learning_pipeline = learning_pipeline
        self.allow_default_learning_pipeline = allow_default_learning_pipeline
        self.introspector = introspector or QualiaIntrospector()
        self.continuity = continuity or ContinuityEngine(db_path=db_path)
        self.meaning = meaning or MeaningEngine()
        self.fragmentation = fragmentation or FragmentationDetector()

    def publish_experience(
        self, experience: NeuronExperience, *, ingest_learning: bool = True
    ) -> dict[str, Any]:
        bundle = self.router.route(experience)
        if ingest_learning and bundle.learning_candidate:
            self._require_learning_backend()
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
        defer_learning: bool = False,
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
        if defer_learning and not ingest_learning:
            raise ValueError("deferred learning requires ingestion intent")
        if not self.continuity.shares_database(self.store.db_path):
            raise ValueError("Qualia and continuity must share a persistent database")
        if self.store.db_path.resolve() != self.db_path.resolve():
            raise ValueError("foreign Qualia store")
        with self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            chain = self.continuity.build_chain(
                packet_id="",
                run_id=experience.run_id,
                parent_packet_id=parent_packet_id,
                parent_run_id=parent_run_id,
                _conn=conn,
            )
            bundle = self.router.route(experience)
            if ingest_learning and not defer_learning and bundle.learning_candidate:
                self._require_learning_backend()
            self.store.persist_bundle(bundle, _conn=conn)
            state = self.compute_state(experience.run_id, _conn=conn)

            meaning_score = self.meaning.score(
                experience=experience,
                state=state,
                mission_context=mission_context,
            )

            recent: list[NeuronExperience | dict[str, Any]] = list(
                self.store.list_experiences(
                    run_id=experience.run_id, limit=50, _conn=conn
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
                evidence=EvidenceVector(sources=list(experience.evidence_refs)),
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
                parent_run_id=parent_run_id,
                summary_hash=hashlib.sha256(
                    experience.observation.encode()
                ).hexdigest(),
                _conn=conn,
            )
            if defer_learning:
                record_publication(conn, packet, bundle.learning_candidate)

        # LearningPipeline has independent transactions. Never ingest before
        # the complete experience commits. A later ingestion failure does not
        # undo a committed packet; recovery/outbox is a separate concern.
        if ingest_learning and not defer_learning:
            self.route_to_learning(experience)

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

    def _require_learning_backend(self) -> None:
        if self.learning_pipeline is None and not self.allow_default_learning_pipeline:
            raise RuntimeError("learning backend unavailable; use deferred publication")

    def route_to_learning(self, experience: NeuronExperience) -> dict[str, Any] | None:
        candidate = self.router.to_learning_candidate(experience)
        if not candidate:
            return None
        source_ref = candidate.get("source_ref", "")
        self._require_learning_backend()
        pipe = self.learning_pipeline
        if pipe is None:
            # Desktop compatibility: load only when immediate ingestion is requested.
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

    def compute_state(
        self, run_id: str, *, _conn: sqlite3.Connection | None = None
    ) -> QualiaState:
        signals = self.store.list_signals(run_id=run_id, limit=200, _conn=_conn)
        experiences = self.store.list_experiences(run_id=run_id, limit=200, _conn=_conn)
        state = compute_qualia_state(run_id, signals=signals, experiences=experiences)
        self.store.store_state(state, _conn=_conn)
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
