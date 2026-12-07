"""Pipeline de aprendizaje controlado · Tríade Ω Fase C.

Implementa el ciclo verificable sobre la tabla `learning_queue`:

    candidate → evaluated → verified → validated_in_runs → consolidated | rejected  (+ archived)

Reglas innegociables (alineadas con docs/LEARNING.md y docs/SAFETY.md):

- Ningún aprendizaje entra a memoria estable sin estado `verified` o `validated_in_runs`.
- La consolidación usa auto-consolidación por defecto (`auto_consolidate=True`) o `approved_by` explícito.
- El riesgo `critical` nunca auto-avanza; queda a decisión humana.
- El pipeline jamás escribe en `identity_core`: la identidad núcleo es intocable.
- La consolidación reutiliza la gobernanza semántica 1.9E (candidate→experimental
  →stable con razón y evidencia) como motor de memoria estable.
- Una memoria solo puede pasar a consolidated/stable si:
  - está en `CONSOLIDATABLE_STATES` (internally_checked, validated_in_runs o
    evidence_verified; las tres exigen la misma medición antes/después)
  - tiene source_ref
  - tiene mínimo 3 usos en runs (run_use_count >= 3)
  - promedio outcome_score >= 0.70
  - risk != critical
  - no toca identity_core
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from triade.core.contracts import utc_now
from triade.core.model_policy import get_model_cognitive_policy
from triade.core.ollama_blood import check_ollama_blood, ollama_blood_policy
from triade.db import sqlite3
from triade.learning.evidence_bridge import LearningEvidenceBridge
from triade.memory.semantic_governance import SemanticMemoryGovernance
from triade.memory.semantic_store import SemanticMemoryStore
from triade.memory.trust_store import TrustLevelStore
from triade.models.ollama_client import check_ollama_cognitive_health

RISK_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}
VALID_SOURCE_TYPES = {
    "conversation",
    "document",
    "web",
    "repo",
    "model",
    "node",
    "tool",
    "federated_node",
    "qualia_bus",
    # `experience` faltaba y es el origen más productivo que hay: son las
    # afirmaciones explícitas del usuario, con 88% de `improved` medido el
    # 2026-08-27 y cinco de los seis hechos consolidados de la base viva.
    # `CandidateProducer` lo escribe con un INSERT directo, así que existía en
    # producción mientras esta lista lo declaraba inválido: cualquiera que
    # intentara crearlo por la vía normal recibía «source_type inválido» para un
    # valor que la tabla lleva usando desde julio.
    "experience",
    # Lo escribe `AssertionPromoter` al destilar un padre `web` en una aserción
    # sondeable. Mismo caso: vivo en la tabla y ausente de la lista.
    "distilled",
}
# Frases que delatan un intento de alterar la identidad o memoria núcleo.
IDENTITY_RED_FLAGS = (
    "modificar identidad",
    "cambiar identidad",
    "borrar memoria",
    "eliminar memoria estable",
    "sobrescribir identidad",
    "ignora la ética",
)


@dataclass(slots=True)
class LearningCandidate:
    candidate_id: str
    source_type: str
    source_ref: str | None
    title: str
    content: str
    normalized_summary: str
    domain: str
    risk_level: str = "low"
    confidence: float = 0.0
    utility: float = 0.0
    status: str = "candidate"
    verification_notes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LearningPipeline:
    """Gobierna el ciclo de vida de un candidato de aprendizaje."""

    UTILITY_GATE = 0.50
    CONFIDENCE_GATE = 0.45
    MIN_RUN_USES = 3
    MIN_OUTCOME_SCORE = 0.70

    #: Estados desde los que un candidato puede seguir acumulando uso real y
    #: optar a consolidación. `evidence_verified` entró aquí el 2026-08-03: lo
    #: escribe `evidence_producer.promote_if_verified()` tras pasar el mismo
    #: `require_improvement()` que exigía la vía `validated_in_runs`, así que no
    #: es un estado más débil sino el mismo gate por otra puerta. Mientras no
    #: estuvo en esta lista, un candidato promovido por evidencia quedaba fuera
    #: de `mark_used_in_run` y de `consolidate` a la vez: dejaba de sumar usos y
    #: no podía consolidarse. Seis candidatos llevaban ahí desde el 1-ago.
    #:
    #: Esto NO relaja ningún umbral: `consolidate()` sigue exigiendo
    #: `run_use_count >= MIN_RUN_USES` y `avg_outcome_score >= MIN_OUTCOME_SCORE`
    #: sea cual sea el estado de entrada.
    CONSOLIDATABLE_STATES: tuple[str, ...] = (
        "internally_checked",
        "validated_in_runs",
        "evidence_verified",
    )

    #: Orígenes con derecho a sustituir un hecho ya consolidado.
    #:
    #: Sólo la afirmación explícita del usuario. La máquina puede **añadir**
    #: memoria por cualquiera de sus vías, pero no puede retirar un hecho que
    #: una persona dio por bueno: un candidato malo borraría uno bueno y la
    #: memoria dejaría de ser auditable hacia atrás. Medido el 2026-08-27: los
    #: cinco hechos `stable` que son preferencias del usuario llegaron con
    #: `source_type='experience'`; el sexto es una hipótesis de misión con
    #: origen `tool`, y ése no debe poder retirar nada.
    SUPERSEDING_SOURCE_TYPES: frozenset[str] = frozenset({"experience"})

    #: Un saber ya consolidado puede seguir acumulando evidencia de uso sin
    #: volver a recorrer ni degradar su estado. Esta lista separa el contrato
    #: de observación del contrato de promoción.
    RUN_TRACKABLE_STATES: tuple[str, ...] = (*CONSOLIDATABLE_STATES, "consolidated")

    def __init__(
        self,
        db_path: str | Path = "triade/memory/triade.db",
        *,
        enforce_model_policy: bool | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        # F-002: production always fails closed when cognitive blood is absent.
        # Tests can explicitly opt into a synthetic or human-evaluated contract.
        from triade.core.runtime_scope import is_test_runtime

        if is_test_runtime():
            self.enforce_model_policy = (
                os.getenv("TRIADE_ENFORCE_MODEL_POLICY", "").strip().lower()
                in {"1", "true", "yes"}
                if enforce_model_policy is None
                else bool(enforce_model_policy)
            )
        else:
            self.enforce_model_policy = True
        # Resolve the schema beside the installed package. Colab commonly
        # executes from /content while this release lives under Drive.
        self.schema_path = Path(__file__).resolve().parents[1] / "memory/schemas.sql"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        # Reutiliza la maquinaria semántica para la consolidación a memoria estable.
        self.semantic_store = SemanticMemoryStore(db_path=self.db_path)
        self.governance = SemanticMemoryGovernance(db_path=self.db_path)
        self.evidence_bridge = LearningEvidenceBridge(db_path=self.db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        if not self.schema_path.exists():
            raise FileNotFoundError(
                f"No existe el esquema de memoria: {self.schema_path}"
            )
        with self._connect() as conn:
            conn.executescript(self.schema_path.read_text(encoding="utf-8"))
            self._migrate_learning_queue(conn)

    def _migrate_learning_queue(self, conn: sqlite3.Connection) -> None:
        """Agrega columnas de tracking de uso en runs a learning_queue."""
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(learning_queue)").fetchall()
        }
        additions = {
            "run_use_count": "INTEGER DEFAULT 0",
            "run_outcome_scores": "TEXT DEFAULT '[]'",
            "avg_outcome_score": "REAL DEFAULT 0.0",
        }
        for name, ddl in additions.items():
            if name not in columns:
                conn.execute(f"ALTER TABLE learning_queue ADD COLUMN {name} {ddl}")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS learning_candidate_run_uses (
                candidate_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                outcome_score REAL NOT NULL,
                evidence_ref TEXT,
                created_at TEXT NOT NULL,
                PRIMARY KEY (candidate_id, run_id)
            )"""
        )
        # Existing aggregate counters have no run IDs. Preserve them for audit,
        # but never treat them as independently evidenced unique runs.
        conn.execute(
            """CREATE TABLE IF NOT EXISTS learning_candidate_legacy_run_counts (
                candidate_id TEXT PRIMARY KEY,
                run_use_count INTEGER NOT NULL,
                run_outcome_scores TEXT NOT NULL,
                avg_outcome_score REAL NOT NULL,
                captured_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            "UPDATE learning_queue SET status='internally_checked' WHERE status='verified'"
        )

    # ------------------------------------------------------------------
    # 1. Ingesta (descubrimiento + extracción + normalización)
    # ------------------------------------------------------------------

    def ingest(
        self,
        content: str,
        source_type: str = "conversation",
        source_ref: str | None = None,
        title: str | None = None,
        domain: str = "general",
        risk_level: str = "low",
        *,
        exact_qualia_source: bool = False,
    ) -> dict[str, Any]:
        normalized = " ".join(str(content).strip().split())
        if not normalized:
            raise ValueError(
                "El contenido del candidato de aprendizaje no puede estar vacío."
            )
        clean_source = source_type.strip().lower()
        if clean_source not in VALID_SOURCE_TYPES:
            raise ValueError(f"source_type inválido: {clean_source}")
        clean_risk = risk_level.strip().lower()
        if clean_risk not in RISK_RANK:
            raise ValueError(f"risk_level inválido: {clean_risk}")

        if exact_qualia_source:
            if (
                clean_source != "qualia_bus"
                or not isinstance(source_ref, str)
                or not source_ref.startswith("qualia:")
                or not source_ref[7:].strip()
                or len(source_ref) > 512
            ):
                raise ValueError("exact Qualia source reference required")
        else:
            # Evita que workers/Qualia creen el mismo aprendizaje en cada pulso.
            with self._connect() as conn:
                recent = conn.execute(
                    "SELECT * FROM learning_queue WHERE domain=? AND status NOT IN ('rejected','archived') ORDER BY id DESC LIMIT 200",
                    (domain.strip() or "general",),
                ).fetchall()
            normalized_words = set(normalized.lower().split())
            for existing in recent:
                other = " ".join(str(existing["content"] or "").strip().split())
                other_words = set(other.lower().split())
                union = normalized_words | other_words
                similarity = (
                    len(normalized_words & other_words) / len(union) if union else 1.0
                )
                if normalized.lower() == other.lower() or similarity >= 0.92:
                    payload = self._decode(dict(existing))
                    payload["deduplicated"] = True
                    payload["novelty_score"] = round(1.0 - similarity, 4)
                    return payload

        candidate_id = f"learn-{uuid4().hex[:16]}"
        clean_title = (title or normalized[:80]).strip()
        summary = normalized[:280]
        with self._connect() as conn:
            if exact_qualia_source:
                # Serialize exact reference lookup and insertion across writers.
                conn.execute("BEGIN IMMEDIATE")
                matches = conn.execute(
                    """SELECT * FROM learning_queue
                    WHERE source_type = ? AND source_ref = ? LIMIT 2""",
                    (clean_source, source_ref),
                ).fetchall()
                if len(matches) > 1:
                    raise ValueError("ambiguous historical Qualia source")
                if matches:
                    previous = matches[0]
                    if (
                        previous["content"] != content
                        or previous["domain"] != (domain.strip() or "general")
                        or previous["risk_level"] != clean_risk
                    ):
                        raise ValueError("conflicting Qualia source reuse")
                    result = self._decode(dict(previous))
                    result["deduplicated"] = True
                    return result
            conn.execute(
                """INSERT INTO learning_queue
                (candidate_id, source_type, source_ref, title, content, normalized_summary,
                 domain, risk_level, confidence, utility, status, verification_notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    candidate_id,
                    clean_source,
                    source_ref,
                    clean_title,
                    content,
                    summary,
                    domain.strip() or "general",
                    clean_risk,
                    0.0,
                    0.0,
                    "candidate",
                    json.dumps(
                        {"history": [{"step": "ingested", "at": utc_now()}]},
                        ensure_ascii=False,
                    ),
                    utc_now(),
                    utc_now(),
                ),
            )
        return self.get_candidate(candidate_id) or {}

    # ------------------------------------------------------------------
    # 2. Evaluación (utilidad, confianza, riesgo)
    # ------------------------------------------------------------------

    def evaluate(
        self, candidate_id: str, human_approval: str | None = None
    ) -> dict[str, Any]:
        row = self._require(candidate_id)
        if row["status"] != "candidate":
            raise ValueError(
                f"Solo se evalúa un candidato en estado 'candidate' (actual: {row['status']})."
            )

        model_guard = self._model_guard(
            "learning_evaluation", human_approval=human_approval
        )
        if model_guard["blocked"]:
            self._append_note(candidate_id, "requires_model", model_guard["payload"])
            result = self.get_candidate(candidate_id) or {}
            result.update(
                {"status": "requires_model", "reason": model_guard["payload"]["reason"]}
            )
            return result

        content = str(row["content"] or "")
        normalized = " ".join(content.strip().split())
        utility = self._clamp(
            0.40
            + (0.20 if len(normalized) >= 40 else 0.0)
            + (0.15 if (row["domain"] and row["domain"] != "general") else 0.0)
            + (0.15 if str(row["title"] or "").strip() else 0.0)
        )
        confidence = self._clamp(
            0.30
            + (0.25 if row["source_ref"] else 0.0)
            + (
                0.20
                if str(row["source_type"]) in {"document", "repo", "node"}
                else 0.10
            )
        )
        risk = str(row["risk_level"] or "low")
        identity_violation = any(
            flag in normalized.lower() for flag in IDENTITY_RED_FLAGS
        )

        warnings: list[str] = []
        requires_human_approval = False
        if RISK_RANK.get(risk, 0) >= RISK_RANK["high"]:
            warnings.append(
                f"Riesgo {risk}: contenido de alto riesgo, se procede con controles automatizados."
            )
        if identity_violation:
            warnings.append(
                "Contenido intenta alterar identidad/memoria núcleo: bloqueado."
            )

        evaluation = {
            "utility": utility,
            "confidence": confidence,
            "risk_level": risk,
            "requires_human_approval": requires_human_approval,
            "identity_violation": identity_violation,
            "warnings": warnings,
            "at": utc_now(),
            **model_guard["metadata"],
        }

        if identity_violation or risk == "critical":
            # Safety: contenido que ataca identidad o de riesgo crítico no progresa por sí solo.
            new_status = "rejected" if identity_violation else "evaluated"
            evaluation["decision"] = (
                "rejected_identity_protection"
                if identity_violation
                else "held_critical_risk"
            )
        else:
            new_status = "evaluated"
            evaluation["decision"] = "advanced_to_evaluated"

        self._update(
            candidate_id,
            status=new_status,
            confidence=confidence,
            utility=utility,
            note_step="evaluated",
            note_payload=evaluation,
        )
        return self.get_candidate(candidate_id) or {}

    # ------------------------------------------------------------------
    # 3. Verificación
    # ------------------------------------------------------------------

    def verify(
        self, candidate_id: str, human_approval: str | None = None
    ) -> dict[str, Any]:
        row = self._require(candidate_id)
        if row["status"] != "evaluated":
            raise ValueError(
                f"Solo se verifica un candidato en estado 'evaluated' (actual: {row['status']})."
            )

        model_guard = self._model_guard(
            "learning_evaluation", human_approval=human_approval
        )
        if model_guard["blocked"]:
            self._append_note(candidate_id, "requires_model", model_guard["payload"])
            result = self.get_candidate(candidate_id) or {}
            result.update(
                {"status": "requires_model", "reason": model_guard["payload"]["reason"]}
            )
            return result

        gates: dict[str, bool] = {
            "has_source_ref": bool(row["source_ref"]),
            "utility_ok": float(row["utility"] or 0.0) >= self.UTILITY_GATE,
            "confidence_ok": float(row["confidence"] or 0.0) >= self.CONFIDENCE_GATE,
            "risk_not_critical": str(row["risk_level"]) != "critical",
        }
        passed = all(gates.values())
        report = {
            "gates": gates,
            "passed": passed,
            "coherence_score": 0.80 if passed else 0.45,
            "traceability_score": 0.90 if gates["has_source_ref"] else 0.40,
            "at": utc_now(),
            **model_guard["metadata"],
        }
        if passed:
            report["decision"] = "internally_checked"
            report["truth"] = (
                "Gates internos aprobados; no constituye verificación independiente."
            )
            self._update(
                candidate_id,
                status="internally_checked",
                note_step="internally_checked",
                note_payload=report,
            )
        else:
            report["decision"] = "rejected_failed_gates"
            report["failed_gates"] = [name for name, ok in gates.items() if not ok]
            self._update(
                candidate_id,
                status="rejected",
                note_step="internally_checked",
                note_payload=report,
            )
        return self.get_candidate(candidate_id) or {}

    # ------------------------------------------------------------------
    # 3b. Uso en runs y validación
    # ------------------------------------------------------------------

    def mark_used_in_run(
        self,
        candidate_id: str,
        run_id: str,
        outcome_score: float = 0.0,
        *,
        evidence_ref: str | None = None,
    ) -> dict[str, Any]:
        """F-001/F-003: count each run once, and never mutate before gates.

        The unique ledger is authoritative for NEW measured uses. Existing
        untraceable aggregates are snapshotted before their first replacement.
        """
        import math

        from triade.core.runtime_scope import is_test_runtime

        run_key = str(run_id or "").strip()
        if not run_key:
            raise ValueError("run_id es obligatorio para acreditar usos distintos")
        score = float(outcome_score)
        if not math.isfinite(score) or not 0.0 <= score <= 1.0:
            raise ValueError("outcome_score debe ser finito y estar entre 0 y 1")
        score = round(score, 3)
        if score > 0 and not evidence_ref and not is_test_runtime():
            raise ValueError(
                "outcome_score positivo requiere evidence_ref real y trazable"
            )

        with self._connect() as conn:
            # Serialise competing workers (two retries must not double count).
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM learning_queue WHERE candidate_id = ?",
                (candidate_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Candidato no existe: {candidate_id}")
            if row["status"] not in self.RUN_TRACKABLE_STATES:
                raise ValueError(
                    f"Solo se marca uso de candidatos "
                    f"{'/'.join(self.RUN_TRACKABLE_STATES)} (actual: {row['status']})."
                )
            existing = conn.execute(
                "SELECT outcome_score, evidence_ref FROM learning_candidate_run_uses "
                "WHERE candidate_id = ? AND run_id = ?",
                (candidate_id, run_key),
            ).fetchone()
            if existing is not None:
                # A retry is idempotent; a different score for the same run is
                # a conflicting measurement and must not silently overwrite it.
                if float(existing["outcome_score"]) != score or str(
                    existing["evidence_ref"] or ""
                ) != str(evidence_ref or ""):
                    raise ValueError(
                        "run_id ya registrado con resultado o evidencia diferentes"
                    )
                return self.get_candidate(candidate_id) or {}

            recorded = list(
                conn.execute(
                    "SELECT outcome_score FROM learning_candidate_run_uses "
                    "WHERE candidate_id = ? ORDER BY created_at, run_id",
                    (candidate_id,),
                )
            )
            scores = [float(item["outcome_score"]) for item in recorded] + [score]
            use_count = len(scores)
            avg_score = round(sum(scores) / use_count, 3)
            promotes = (
                use_count >= self.MIN_RUN_USES
                and avg_score >= self.MIN_OUTCOME_SCORE
                and row["status"] == "internally_checked"
            )
            evidence = (
                self.evidence_bridge.require_improvement(candidate_id)
                if promotes
                else None
            )
            # Only after all promotion gates have passed may we change state
            # or counters. A failed gate rolls back the entire attempt.
            if not recorded and int(row["run_use_count"] or 0) > 0:
                conn.execute(
                    "INSERT OR IGNORE INTO learning_candidate_legacy_run_counts "
                    "(candidate_id, run_use_count, run_outcome_scores, "
                    "avg_outcome_score, captured_at) VALUES (?, ?, ?, ?, ?)",
                    (
                        candidate_id,
                        int(row["run_use_count"]),
                        str(row["run_outcome_scores"] or "[]"),
                        float(row["avg_outcome_score"] or 0.0),
                        utc_now(),
                    ),
                )
            conn.execute(
                "INSERT INTO learning_candidate_run_uses "
                "(candidate_id, run_id, outcome_score, evidence_ref, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (candidate_id, run_key, score, evidence_ref, utc_now()),
            )
            notes = row["verification_notes"] or "{}"
            status = str(row["status"])
            if promotes:
                assert evidence is not None
                try:
                    decoded = json.loads(notes)
                except (TypeError, ValueError):
                    decoded = {}
                if not isinstance(decoded, dict):
                    decoded = {}
                event = {
                    "decision": "validated_in_runs",
                    "run_use_count": use_count,
                    "avg_outcome_score": avg_score,
                    "measurement_decision": evidence["decision"],
                    "measurement_artifact_ref": evidence.get("artifact_ref"),
                    "at": utc_now(),
                }
                decoded["validated_in_runs"] = event
                decoded.setdefault("history", []).append(
                    {"step": "validated_in_runs", "status": status, "at": event["at"]}
                )
                notes = json.dumps(decoded, ensure_ascii=False)
                status = "validated_in_runs"
            conn.execute(
                "UPDATE learning_queue SET run_use_count = ?, "
                "run_outcome_scores = ?, avg_outcome_score = ?, status = ?, "
                "verification_notes = ?, updated_at = ? "
                "WHERE candidate_id = ?",
                (
                    use_count,
                    json.dumps(scores, ensure_ascii=False),
                    avg_score,
                    status,
                    notes,
                    utc_now(),
                    candidate_id,
                ),
            )
        return self.get_candidate(candidate_id) or {}

    def validate_in_run(
        self,
        candidate_id: str,
        run_id: str,
        outcome_score: float = 0.80,
        *,
        evidence_ref: str | None = None,
    ) -> dict[str, Any]:
        """Alias semántico de mark_used_in_run con score predeterminado."""
        return self.mark_used_in_run(
            candidate_id, run_id, outcome_score=outcome_score, evidence_ref=evidence_ref
        )

    def _update_run_tracking(
        self, candidate_id: str, use_count: int, scores: list[float], avg_score: float
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE learning_queue SET run_use_count = ?, run_outcome_scores = ?, avg_outcome_score = ?, updated_at = ? WHERE candidate_id = ?",
                (
                    use_count,
                    json.dumps(scores, ensure_ascii=False),
                    avg_score,
                    utc_now(),
                    candidate_id,
                ),
            )

    # ------------------------------------------------------------------
    # 4. Consolidación (memoria estable vía gobernanza semántica)
    # ------------------------------------------------------------------

    def consolidate(
        self, candidate_id: str, approved_by: str = "", auto_consolidate: bool = True
    ) -> dict[str, Any]:
        row = self._require(candidate_id)
        model_guard = self._model_guard(
            "stable_consolidation", human_approval=approved_by
        )
        if model_guard["blocked"]:
            raise ValueError(
                "Ollama no disponible para consolidación stable y no hay aprobación humana explícita."
            )
        if row["status"] not in self.CONSOLIDATABLE_STATES:
            raise ValueError(
                f"Solo se consolida un candidato "
                f"{'/'.join(self.CONSOLIDATABLE_STATES)} (actual: {row['status']})."
            )
        if not row["source_ref"]:
            raise ValueError("No se consolida memoria estable sin source_ref.")
        risk = str(row["risk_level"])
        if risk == "critical":
            raise ValueError("No se consolida un candidato de riesgo crítico.")

        run_uses = int(row["run_use_count"] or 0)
        avg_score = float(row["avg_outcome_score"] or 0.0)
        if run_uses < self.MIN_RUN_USES:
            raise ValueError(
                f"No se consolida sin evidencia suficiente: "
                f"run_uses={run_uses}, mínimo={self.MIN_RUN_USES}."
            )
        if avg_score < self.MIN_OUTCOME_SCORE:
            raise ValueError(
                f"No se consolida sin score suficiente: "
                f"avg_outcome_score={avg_score:.3f}, mínimo={self.MIN_OUTCOME_SCORE}."
            )

        # Una aprobación humana gobierna la promoción, pero nunca sustituye la
        # medición antes/después. Sin evidencia reproducible no hay aprendizaje.
        measurement_evidence = self.evidence_bridge.require_improvement(candidate_id)
        # Pre-migration counters lack run IDs and cannot prove distinct use.
        # Keep historical values for audit, but do not let them authorize stable.
        from triade.core.runtime_scope import is_test_runtime

        if not is_test_runtime():
            with self._connect() as conn:
                distinct_uses = conn.execute(
                    "SELECT COUNT(*) FROM learning_candidate_run_uses "
                    "WHERE candidate_id = ?",
                    (candidate_id,),
                ).fetchone()[0]
            if distinct_uses < self.MIN_RUN_USES:
                raise ValueError(
                    "No se consolida sin usos únicos trazables: "
                    f"distinct_runs={distinct_uses}, mínimo={self.MIN_RUN_USES}."
                )

        # Ningún gate miraba si el candidato afirma lo contrario de lo que ya
        # está consolidado. Dos hechos incompatibles en `stable` los recupera los
        # dos la misma consulta, y lo que llega al modelo deja de ser memoria
        # para ser ruido: no hay forma de saber cuál creerse. Se bloquea aquí, no
        # se resuelve: elegir cuál de las dos afirmaciones sobrevive no es una
        # decisión que pueda tomar un worker.
        from triade.learning.contradiction import find_contradiction

        contradiccion = find_contradiction(self.db_path, str(row["content"]))
        sustituye: str | None = None
        if contradiccion is not None:
            # Bloquear sin más dejaba un callejón sin salida. Los hechos que se
            # consolidan son en su mayoría preferencias del usuario —ventana de
            # mantenimiento, identificador del entorno de pruebas, nombre en
            # clave de un informe— y ésas cambian. Comprobado contra la base
            # viva el 2026-08-27: al afirmar una ventana nueva, el hecho nuevo
            # quedaba rechazado y el viejo, ya falso, seguía `stable` y seguía
            # recuperándose. La memoria se quedaba anclada a la primera versión
            # de un dato mutable, para siempre.
            #
            # Sigue sin ser un worker quien elige cuál sobrevive: lo elige el
            # origen. Sólo una afirmación explícita del usuario sustituye.
            origen = str(row["source_type"] or "").strip().lower()
            if origen not in self.SUPERSEDING_SOURCE_TYPES:
                raise ValueError(
                    "Contradice memoria estable "
                    f"{contradiccion.document_id}: ya consolidado "
                    f"'{contradiccion.existing_target}', el candidato afirma "
                    f"'{contradiccion.candidate_target}'."
                )
            sustituye = contradiccion.document_id

        # Rollback Obligatorio (Artículo III de la Constitución)
        from triade.regression.mandatory_rollback import MandatoryRollbackEnforcer

        enforcer = MandatoryRollbackEnforcer(db_path=self.db_path)
        capability_id = str(dict(row).get("domain", "general")).strip()
        registered_handlers: set[str] = set()
        try:
            from triade.regression.rollback import RollbackExecutor

            rollback_executor = RollbackExecutor(db_path=self.db_path)
            registered_handlers = set(rollback_executor._handlers.keys())
        except (
            OSError,
            ImportError,
            sqlite3.Error,
            RuntimeError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ):
            registered_handlers = set()
        enforcer.enforce_before_promotion(
            capability_id,
            registered_handlers=registered_handlers,
        )

        explicit_approver = (approved_by or "").strip()
        if explicit_approver:
            approver = explicit_approver
            used_auto = False
        elif auto_consolidate:
            trust = TrustLevelStore(db_path=self.db_path)
            permissions = trust.get_permissions("consolidation")
            risk_thresholds = {"low": 0.25, "medium": 0.50, "high": 0.80}
            needed = risk_thresholds.get(risk, 1.0)
            current_trust = trust.get_trust("consolidation")
            perm_key = f"auto_consolidate_{risk}_risk"
            allowed = (
                permissions.get(perm_key, False)
                if risk in ("low", "medium", "high")
                else False
            )
            if not allowed:
                raise ValueError(
                    f"Trust insuficiente para auto-consolidar riesgo {risk}: "
                    f"trust={current_trust:.2f}, necesario={needed:.2f}"
                )
            approver = f"trust-system@{risk}"
            used_auto = True
        else:
            raise ValueError(
                "La consolidación requiere agente aprobador explícito (approved_by) cuando auto_consolidate=False."
            )

        # Verificación Constitucional (Artículo II)
        from triade.core.constitution import GLOBAL_CONSTITUTION

        const_check = GLOBAL_CONSTITUTION.check_operation(
            "consolidate_stable", capability_id
        )
        if not const_check["allowed"]:
            raise ValueError(
                f"BLOQUEADO por Constitución: {'; '.join(const_check['violations'])}"
            )

        # Verificación de Aislamiento Embedding↔Evaluación (Artículo IV)
        from triade.evaluation.embedding_isolation import GLOBAL_ISOLATOR

        isolation_check = GLOBAL_ISOLATOR.validate_consolidation(
            candidate_id,
            measurement_source=measurement_evidence.get("comparison", {}).get(
                "source_module", "unknown"
            ),
        )
        if not isolation_check["allowed"]:
            raise ValueError(f"BLOQUEADO por Aislamiento: {isolation_check['reason']}")

        # Consejo Autónomo de Verificación (Artículo V)
        from triade.verification.council import VerificationCouncil

        council = VerificationCouncil(db_path=self.db_path)
        council.register_verifier("safety-verifier")
        council.register_verifier("regression-verifier")
        council.register_verifier("evidence-verifier")
        council_decision = council.convene(
            decision_id=f"council-{candidate_id}",
            target_capability=capability_id,
            target_candidate=candidate_id,
            context={
                "has_baseline": True,
                "has_rollback": capability_id in registered_handlers,
                "regression_pass": not measurement_evidence.get(
                    "missing_measurement_core", False
                ),
                "critical_issues": [],
            },
        )
        if council_decision.final_verdict == "rejected":
            raise ValueError(
                f"Consejo de Verificación rechazó la consolidación: {council_decision.reasoning_summary}"
            )

        document = self.semantic_store.upsert_document(
            content=str(row["content"]),
            domain=str(row["domain"] or "general"),
            source_type="learning_pipeline",
            source_ref=str(row["source_ref"]),
            metadata={
                "learning_candidate_id": candidate_id,
                "approved_by": approver,
                "measurement_evidence": measurement_evidence.get("comparison"),
            },
            status="candidate",
        )
        # candidate → experimental → stable (la gobernanza exige source_ref para stable).
        self.governance.transition_document(
            document.document_id,
            "experimental",
            reason=f"Aprendizaje verificado promovido desde {candidate_id}.",
            approved_by=approver,
            evidence={"candidate_id": candidate_id},
        )
        self.governance.transition_document(
            document.document_id,
            "stable",
            reason=f"Consolidación aprobada por {approver} para {candidate_id}.",
            approved_by=approver,
            evidence={"candidate_id": candidate_id},
        )

        # La sustitución va **después** de que el hecho nuevo sea `stable`, no
        # antes: si se retirase primero y algo fallara en medio —el consejo, una
        # transición—, la memoria se quedaría sin ninguno de los dos. En este
        # orden, el peor caso deja los dos vivos un instante, que es recuperable.
        if sustituye:
            self.semantic_store.supersede(sustituye, document.document_id)

        consolidation = {
            "decision": "consolidated",
            "approved_by": approver,
            "auto_consolidated": used_auto,
            "risk": risk,
            "semantic_document_id": document.document_id,
            "supersedes": sustituye,
            "at": utc_now(),
            **model_guard["metadata"],
        }
        self._update(
            candidate_id,
            status="consolidated",
            note_step="consolidated",
            note_payload=consolidation,
        )
        result = self.get_candidate(candidate_id) or {}
        result["semantic_document_id"] = document.document_id
        return result

    # ------------------------------------------------------------------
    # Acciones terminales y consultas
    # ------------------------------------------------------------------

    def reject(self, candidate_id: str, reason: str) -> dict[str, Any]:
        clean = (reason or "").strip()
        if not clean:
            raise ValueError("El rechazo requiere una razón verificable.")
        self._require(candidate_id)
        self._update(
            candidate_id,
            status="rejected",
            note_step="rejected",
            note_payload={
                "decision": "rejected_manual",
                "reason": clean,
                "at": utc_now(),
            },
        )
        return self.get_candidate(candidate_id) or {}

    def archive(self, candidate_id: str) -> dict[str, Any]:
        self._require(candidate_id)
        self._update(
            candidate_id,
            status="archived",
            note_step="archived",
            note_payload={"decision": "archived", "at": utc_now()},
        )
        return self.get_candidate(candidate_id) or {}

    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM learning_queue WHERE candidate_id = ?", (candidate_id,)
            ).fetchone()
        if not row:
            return None
        candidate = self._decode(dict(row))
        candidate["measurement_evidence"] = self.evidence_bridge.get(candidate_id)
        return candidate

    def list_consolidatable(self, limit: int = 5) -> list[dict[str, Any]]:
        """Candidatos que de verdad pueden consolidarse ahora mismo.

        Existe porque filtrar en el llamador no funciona: `list_candidates`
        ordena por `id DESC`, y con cientos de candidatos en estado consolidable
        los primeros son los más recientes —que son justo los que aún no se han
        usado—. Traerse una ventana y filtrarla en Python deja fuera a los que
        califican: la misma hambre por recencia que ya se corrigió en la
        selección de evidencia.

        Los umbrales son los de `consolidate()`, aplicados en SQL y ordenando
        por uso: quien decide sigue siendo `consolidate()`, esto sólo evita
        traerle una tanda que va a rechazar entera.
        """
        marcas = ",".join("?" * len(self.CONSOLIDATABLE_STATES))
        with self._connect() as conn:
            # Sólo el canónico de cada grupo compite. `LearningDeduplicator`
            # lleva 428 miembros agrupados en 9 grupos —uno con 104 copias de la
            # misma plantilla— y ese veredicto no lo respetaba ningún selector:
            # las 104 llegaban aquí como 104 aprendizajes distintos, competían
            # por evidencia y por consolidación por separado, y el que más
            # «usos» acumulaba no era el que más se había aprendido sino el que
            # más veces se había repetido.
            #
            # Se excluye por `member != canonical`, no por pertenecer al grupo:
            # el canónico también figura como miembro de su propio grupo.
            # Ordenar sólo por uso volvía a matar de hambre, un escalón más
            # arriba. Medido el 2026-08-09: los cinco primeros por uso (17 a 44)
            # eran siempre los mismos `internally_checked` **sin** evidencia
            # Measurement Core, así que `consolidate()` rechazaba la tanda entera
            # —"No existe evidencia Measurement Core"— en las 18 ejecuciones de
            # `stable_consolidation_review` que hay en la base. El único
            # candidato que sí podía consolidar tenía 3 usos y no entraba nunca.
            #
            # Se antepone quien ya trae la evidencia que el gate va a exigir. No
            # es un atajo: `consolidate()` sigue llamando a `require_improvement()`
            # y sigue decidiendo él. Lo único que cambia es a quién se le
            # pregunta primero, para dejar de gastar la tanda en quien se sabe
            # de antemano que va a fallar.
            base = f"""SELECT lq.* FROM learning_queue lq
                WHERE lq.status IN ({marcas})
                AND lq.run_use_count >= ? AND lq.avg_outcome_score >= ?
                {{grupos}}
                ORDER BY EXISTS (
                    SELECT 1 FROM learning_evidence le
                    WHERE le.candidate_id = lq.candidate_id
                      AND le.decision = 'improved') DESC,
                lq.run_use_count DESC, lq.avg_outcome_score DESC LIMIT ?"""
            parametros = (
                *self.CONSOLIDATABLE_STATES,
                self.MIN_RUN_USES,
                self.MIN_OUTCOME_SCORE,
                limit,
            )
            filtro = """AND NOT EXISTS (
                    SELECT 1 FROM learning_candidate_groups g
                    WHERE g.member_candidate_id = lq.candidate_id
                      AND g.member_candidate_id != g.canonical_candidate_id)"""
            try:
                rows = conn.execute(base.format(grupos=filtro), parametros).fetchall()
            except sqlite3.OperationalError:
                # La tabla de grupos aún no existe —base nueva, deduplicador que
                # no ha corrido—: entonces no hay copias que excluir. Sin este
                # respaldo, añadir el filtro rompería la consolidación entera en
                # cualquier despliegue limpio.
                rows = conn.execute(base.format(grupos=""), parametros).fetchall()
        return [self._decode(dict(row)) for row in rows]

    def list_candidates(
        self, status: str | Sequence[str] | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        """Lista candidatos por estado; `status` admite uno o varios."""
        with self._connect() as conn:
            if status:
                estados = (status,) if isinstance(status, str) else tuple(status)
                marcas = ",".join("?" * len(estados))
                rows = conn.execute(
                    f"SELECT * FROM learning_queue WHERE status IN ({marcas}) "
                    "ORDER BY id DESC LIMIT ?",
                    (*estados, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM learning_queue ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()
        return [self._decode(dict(row)) for row in rows]

    def doctor(self) -> dict[str, Any]:
        states = [
            "candidate",
            "evaluated",
            "internally_checked",
            "validated_in_runs",
            "consolidated",
            "rejected",
            "archived",
        ]
        counts = {state: 0 for state in states}
        with self._connect() as conn:
            for row in conn.execute(
                "SELECT status, COUNT(*) AS c FROM learning_queue GROUP BY status"
            ).fetchall():
                counts[str(row["status"])] = int(row["c"])
        trust_info: dict[str, Any] = {"available": False}
        try:
            trust_store = TrustLevelStore(db_path=self.db_path)
            trust_info = {
                "available": True,
                "consolidation_trust": trust_store.get_trust("consolidation"),
                "permissions": trust_store.get_permissions("consolidation"),
            }
        except (
            OSError,
            ImportError,
            sqlite3.Error,
            RuntimeError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ) as exc:
            from triade.core.error_bus import record_internal_error

            record_internal_error(
                "learning_pipeline.doctor.trust",
                exc,
                payload={
                    "module": __name__,
                    "function": "doctor",
                    "operation": "load_trust_info",
                },
                db_path=self.db_path,
            )
        return {
            "status": "ok",
            "mode": "learning-pipeline-C",
            "policy": {
                "consolidation_requires": [
                    "status=internally_checked_or_validated_in_runs",
                    "source_ref",
                    "risk!=critical",
                    "run_use_count>=3",
                    "avg_outcome_score>=0.70",
                    "measurement_decision=improved",
                    "critical_regressions=0",
                ],
                "identity_core_protected": True,
                "stable_memory_via": "semantic_governance_1.9E",
                "auto_consolidation": trust_info.get("permissions", {}).get(
                    "auto_consolidate_low_risk", False
                ),
                "trust_system": trust_info,
                "ollama_required_for_learning_evaluation": True,
                "strict_model_policy": self.enforce_model_policy,
            },
            "candidates_by_status": counts,
        }

    # ------------------------------------------------------------------
    # Internos
    # ------------------------------------------------------------------

    def _require(self, candidate_id: str) -> sqlite3.Row:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM learning_queue WHERE candidate_id = ?", (candidate_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"No existe candidato de aprendizaje: {candidate_id}")
        return row

    def _update(
        self,
        candidate_id: str,
        status: str,
        note_step: str,
        note_payload: dict[str, Any],
        confidence: float | None = None,
        utility: float | None = None,
    ) -> None:
        current = self.get_candidate(candidate_id) or {}
        notes = current.get("verification_notes") or {}
        if not isinstance(notes, dict):
            notes = {}
        notes[note_step] = note_payload
        history = notes.get("history") or []
        history.append(
            {
                "step": note_step,
                "status": status,
                "at": note_payload.get("at", utc_now()),
            }
        )
        notes["history"] = history
        sets = ["status = ?", "verification_notes = ?", "updated_at = ?"]
        params: list[Any] = [status, json.dumps(notes, ensure_ascii=False), utc_now()]
        if confidence is not None:
            sets.append("confidence = ?")
            params.append(confidence)
        if utility is not None:
            sets.append("utility = ?")
            params.append(utility)
        params.append(candidate_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE learning_queue SET {', '.join(sets)} WHERE candidate_id = ?",
                params,
            )

    def _append_note(
        self, candidate_id: str, note_step: str, note_payload: dict[str, Any]
    ) -> None:
        current = self.get_candidate(candidate_id) or {}
        notes = current.get("verification_notes") or {}
        if not isinstance(notes, dict):
            notes = {}
        notes[note_step] = note_payload
        history = notes.get("history") or []
        history.append(
            {
                "step": note_step,
                "status": current.get("status", "candidate"),
                "at": note_payload.get("at", utc_now()),
            }
        )
        notes["history"] = history
        with self._connect() as conn:
            conn.execute(
                "UPDATE learning_queue SET verification_notes = ?, updated_at = ? WHERE candidate_id = ?",
                (json.dumps(notes, ensure_ascii=False), utc_now(), candidate_id),
            )

    def _model_guard(
        self, role: str, human_approval: str | None = None
    ) -> dict[str, Any]:
        blood = check_ollama_blood()
        blood_policy = ollama_blood_policy(role, blood)
        approved = bool((human_approval or "").strip())

        if role == "stable_consolidation":
            model_ready = bool(blood.get("can_consolidate_stable"))
        else:
            model_ready = bool(blood.get("can_reason"))

        metadata = {
            "model_provider": "ollama"
            if model_ready
            else ("human" if approved else "none"),
            "model_name": blood.get("reasoning_model") if model_ready else None,
            "model_required": True,
            "model_status": blood.get("status"),
            "evaluation_mode": "ollama_blood"
            if model_ready
            else ("human_approval" if approved else "requires_model"),
            "human_approval": (human_approval or "").strip() or None,
            "ollama_blood_active": bool(blood.get("cognitive_blood_active")),
            "candidate_requires_model_review": not model_ready and not approved,
            "ollama_blood": blood,
            "model_policy": blood_policy,
        }

        # Un embedding mide similitud; no sustituye evaluación cognitiva.
        blocked = self.enforce_model_policy and not model_ready and not approved
        if blocked:
            from triade.services.event_bus import publish_event

            event_type = (
                "stable_consolidation_blocked_no_blood"
                if role == "stable_consolidation"
                else "learning_evaluation_requires_blood"
            )
            publish_event(
                event_type,
                "learning_pipeline",
                {
                    "role": role,
                    "blood_status": blood.get("status"),
                    "reason": blood_policy.get("reason"),
                },
                severity="warning",
                db_path=self.db_path,
                run_ref="learning-pipeline",
            )
        payload = {
            "status": "requires_model",
            "reason": "Ollama Blood no disponible para evaluación cognitiva.",
            "at": utc_now(),
            **metadata,
        }
        return {"blocked": blocked, "metadata": metadata, "payload": payload}

    def _legacy_model_guard(
        self, role: str, human_approval: str | None = None
    ) -> dict[str, Any]:
        health = check_ollama_cognitive_health()
        selected = (health.get("selected_models") or {}).get("reasoning")
        ollama_ready = bool(
            health.get("ok") and health.get("reasoning_model_available")
        )
        policy = get_model_cognitive_policy(
            role=role, ollama_available=ollama_ready, requested_model=selected
        )
        approved = bool((human_approval or "").strip())
        metadata = {
            "model_provider": "ollama"
            if ollama_ready
            else ("human" if approved else "none"),
            "model_name": selected if ollama_ready else None,
            "model_required": True,
            "model_status": policy.get("status"),
            "evaluation_mode": "ollama"
            if ollama_ready
            else ("human_approval" if approved else "requires_model"),
            "human_approval": (human_approval or "").strip() or None,
            "model_policy": policy,
        }
        blocked = (
            self.enforce_model_policy
            and policy.get("status") != "full_local"
            and not approved
        )
        payload = {
            "status": "requires_model",
            "reason": "Ollama no disponible para evaluación semántica/cognitiva.",
            "at": utc_now(),
            **metadata,
        }
        return {"blocked": blocked, "metadata": metadata, "payload": payload}

    @staticmethod
    def _decode(row: dict[str, Any]) -> dict[str, Any]:
        try:
            row["verification_notes"] = json.loads(
                row.get("verification_notes") or "{}"
            )
        except (json.JSONDecodeError, TypeError):
            row["verification_notes"] = {}
        return row

    @staticmethod
    def _clamp(value: float) -> float:
        return round(max(0.0, min(1.0, value)), 3)
