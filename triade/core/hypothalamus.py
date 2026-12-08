"""Hipotálamo Emocional · PV-14 with hardware senses, cognitive load, and ViceVirtueState.

Desde Fase F incluye estado emocional persistente: mood (VAD),
fatiga y línea base de PV-7 cargada desde hypothalamus_state.
PV-14 agrega: señales de hardware, carga cognitiva, curiosidad,
incertidumbre, tensiones entre virtudes, y ViceVirtueState wrapper.
"""

from __future__ import annotations

import json
import math
import os
from datetime import UTC
from typing import Any

from triade.core.cognitive_route import select_cognitive_route
from triade.hypothalamus.cognitive_load import CognitiveLoad, CognitiveSnapshot
from triade.hypothalamus.directed_curiosity import observe_curiosity
from triade.hypothalamus.senses import SystemSenses, SystemSnapshot
from triade.hypothalamus.vice_virtue import ViceVirtueState
from triade.memory.hypothalamus_store import EmotionalState, HypothalamusStateStore
from triade.memory.relational_modulation import RelationalModulationStore
from triade.models.model_provider import ModelProvider
from triade.runtime.rest_observation import read_worker_rest

from .contracts import InputPacket, RiskLevel, SignalPacket, Urgency

MOOD_PV7_MODULATION: dict[str, dict[str, float]] = {
    "fatigued": {"diligencia": 0.85, "paciencia": 1.15},
    "engaged": {"diligencia": 1.1, "generosidad": 1.1},
    "anxious": {"diligencia": 1.15, "paciencia": 0.85, "templanza": 0.8},
    "calm": {"paciencia": 1.1, "templanza": 1.1},
    "withdrawn": {"generosidad": 0.85, "caridad": 0.85, "diligencia": 0.85},
    "positive": {"generosidad": 1.1, "caridad": 1.1, "respeto": 1.05},
    "cautious": {"paciencia": 1.05, "templanza": 1.05, "diligencia": 1.1},
}


class Hypothalamus:
    """Analizador de intención, tono, urgencia, riesgo y PV-7.

    Usa modelo local si está disponible y conserva fallback por reglas.
    Desde Fase F mantiene estado emocional persistente.
    PV-14: Integra señales de hardware, carga cognitiva, y ViceVirtueState.
    """

    def __init__(
        self,
        model_client: ModelProvider | None = None,
        model_name: str = "qwen2.5:3b-instruct",
        state_store: HypothalamusStateStore | None = None,
        db_path: str | None = None,
    ) -> None:
        self.model_client = model_client
        self.model_name = model_name
        self.state_store = state_store
        self._cached_mood: EmotionalState | None = None
        self.last_model_result: dict[str, Any] = {
            "provider": "rules",
            "name": "rules-fallback",
            "ok": False,
            "error": None,
        }
        # PV-14: SystemSenses y CognitiveLoad
        resolved_db = db_path or "triade/memory/triade.db"
        self._rest_db_path = (
            state_store.db_path if state_store is not None else resolved_db
        )
        self._relational_store = RelationalModulationStore(resolved_db)
        self._senses = SystemSenses(db_path=resolved_db)
        self._last_snapshot: SystemSnapshot | None = None
        self._last_cognitive: CognitiveSnapshot | None = None
        self._vice_virtue: ViceVirtueState | None = None
        # Auto-crear state_store si db_path fue proveído pero state_store no
        if self.state_store is None and db_path:
            self.state_store = HypothalamusStateStore(db_path=resolved_db)

    @property
    def mood(self) -> EmotionalState | None:
        if self._cached_mood is None and self.state_store is not None:
            self._cached_mood = self.state_store.load_latest()
        return self._cached_mood

    def load_mood(self) -> EmotionalState | None:
        loaded = None
        if self.state_store is not None:
            loaded = self.state_store.load_latest()
        self._cached_mood = loaded
        return loaded

    # --- PV-14: Propiedades de hardware y carga cognitiva ---

    @property
    def last_snapshot(self) -> SystemSnapshot | None:
        """Último snapshot de hardware capturado."""
        return self._last_snapshot

    @property
    def last_cognitive(self) -> CognitiveSnapshot | None:
        """Último cálculo de carga cognitiva."""
        return self._last_cognitive

    @property
    def vice_virtue(self) -> ViceVirtueState:
        """Estado de virtudes/pecados, cargado desde el mood actual."""
        if self._vice_virtue is None:
            current = self.mood
            if current is not None:
                self._vice_virtue = ViceVirtueState.from_dict(current.pv7_baseline)
            else:
                self._vice_virtue = ViceVirtueState.default()
        return self._vice_virtue

    def capture_system_senses(self) -> SystemSnapshot:
        """Captura el estado actual del hardware y sistema."""
        snapshot = self._senses.snapshot()
        self._last_snapshot = snapshot
        try:
            self._senses.save_snapshot(snapshot)
        except (
            OSError,
            ImportError,
            RuntimeError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ):
            pass
        return snapshot

    def compute_cognitive_load(
        self,
        query_novelty: float = 0.5,
        recent_confidence: float = 0.7,
    ) -> CognitiveSnapshot:
        """Calcula la carga cognitiva del sistema."""
        if self._last_snapshot is None:
            self.capture_system_senses()
        snapshot = self._last_snapshot or SystemSnapshot()
        cognitive = CognitiveLoad.compute_with_context(
            snapshot,
            query_novelty=query_novelty,
            recent_confidence=recent_confidence,
        )
        self._last_cognitive = cognitive
        return cognitive

    def get_tensions(self) -> dict[str, float]:
        """Calcula las tensiones actuales entre virtudes."""
        return self.vice_virtue.all_tensions(threshold=0.1)

    def analyze(self, packet: InputPacket) -> SignalPacket:
        # PV-14: Capturar senses del sistema y calcular carga cognitiva
        try:
            self.capture_system_senses()
            cognitive = self.compute_cognitive_load()
        except (
            OSError,
            ImportError,
            RuntimeError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ):
            cognitive = None

        scoped_relational = bool(
            str(packet.context.get("user_id") or "").strip()
            and str(packet.context.get("session_id") or "").strip()
        )
        current_mood = None if scoped_relational else self.load_mood()
        fallback = self._analyze_rules(packet, mood=current_mood)
        if scoped_relational:
            user_id = str(packet.context["user_id"])
            session_id = str(packet.context["session_id"])
            relational = self._relational_store.get(user_id, session_id)
            fallback.pv7 = {
                key: round(0.75 * fallback.pv7[key] + 0.25 * relational["pv7"][key], 4)
                for key in fallback.pv7
            }
            fallback.notes.append(
                "PV-7 modulated by session-scoped relational modulation state; no subjective emotion claim."
            )

        # PV-14: Inyectar señales de carga cognitiva en las notes
        if cognitive:
            fallback.notes.append(
                f"Carga cognitiva: {cognitive.overall_load:.2f} "
                f"(CPU={cognitive.cpu_pressure:.2f}, RAM={cognitive.ram_pressure:.2f}, "
                f"GPU={cognitive.gpu_pressure:.2f})"
            )
            if cognitive.curiosity > 0.5:
                fallback.notes.append(f"Curiosidad alta: {cognitive.curiosity:.2f}")
            if cognitive.uncertainty > 0.5:
                fallback.notes.append(
                    f"Incertidumbre alta: {cognitive.uncertainty:.2f}"
                )

        # PV-14: Actualizar ViceVirtueState con decaimiento temporal
        if current_mood and current_mood.last_active_at:
            try:
                from datetime import datetime

                last = datetime.fromisoformat(current_mood.last_active_at)
                now = datetime.now(UTC)
                elapsed = (now - last).total_seconds()
                if elapsed > 0:
                    self.vice_virtue.decay(rate=0.005, seconds=elapsed)
            except (ValueError, TypeError):
                pass

        # PV-14: Ajustar urgencia si carga cognitiva es alta
        if cognitive and cognitive.overall_load > 0.85 and fallback.urgency == "high":
            fallback.notes.append(
                "Carga cognitiva crítica: urgencia regulada por Hipotálamo."
            )

        if os.getenv("TRIADE_SYMBOLIC_ONTOLOGY_ROUTE", "0") == "1":
            route = select_cognitive_route(
                packet.user_input,
                risk=fallback.risk,
                structured=packet.context.get("declared_output_schema") is not None,
            )
            if route.mode == "symbolic":
                fallback.intent = "analyze"
                fallback.notes.append(
                    "Consulta simbólica exacta; señales de reglas y PV-7 conservados."
                )
                self.last_model_result = {
                    "provider": "rules",
                    "name": (
                        "symbolic-architecture"
                        if route.reason == "architecture_contract"
                        else "symbolic-logic"
                        if route.reason in {"propositional_logic", "logic_error"}
                        else "symbolic-arithmetic"
                    ),
                    "ok": True,
                    "error": None,
                }
                return self._save_and_return(
                    packet.run_id, fallback, current_mood, packet.user_input
                )

        if self.model_client is None:
            self.last_model_result = {
                "provider": "rules",
                "name": "rules-fallback",
                "ok": False,
                "error": None,
            }
            return self._save_and_return(
                packet.run_id, fallback, current_mood, packet.user_input
            )

        system = (
            "Eres el Hipotálamo Emocional de Tríade. "
            "Devuelve SOLO JSON válido con estas claves: intent, tone, urgency, risk, pv7, notes. "
            "intent debe ser conversation, build_or_update, analyze o memory. "
            "urgency debe ser low, medium o high. risk debe ser low, medium, high o critical. "
            "pv7 debe contener humildad, generosidad, respeto, paciencia, templanza, caridad y diligencia con números entre 0 y 1."
        )
        prompt = (
            "Analiza esta entrada del usuario y genera señales afectivo-cognitivas para Tríade.\n\n"
            f"Entrada: {packet.user_input}"
        )
        result = self.model_client.generate(
            self.model_name, prompt=prompt, system=system
        )

        provider = getattr(result, "provider", None)
        if not isinstance(provider, str) or not provider:
            provider = "unknown"
        if not result.ok or not result.text:
            self.last_model_result = {
                "provider": provider,
                "name": self.model_name,
                "ok": False,
                "error": result.error,
            }
            fallback.notes.append(
                "Hipotálamo usó fallback por reglas porque el modelo no generó señales."
            )
            return self._save_and_return(
                packet.run_id, fallback, current_mood, packet.user_input
            )

        parsed = self._parse_model_json(result.text)
        if parsed is None:
            self.last_model_result = {
                "provider": provider,
                "name": self.model_name,
                "ok": False,
                "error": "Respuesta del modelo no fue JSON válido para señales.",
            }
            fallback.notes.append(
                "Hipotálamo usó fallback por reglas porque el JSON del modelo no fue válido."
            )
            return self._save_and_return(
                packet.run_id, fallback, current_mood, packet.user_input
            )

        self.last_model_result = {
            "provider": provider,
            "name": self.model_name,
            "ok": True,
            "error": None,
        }

        proposed_risk = self._safe_risk(parsed.get("risk"), fallback.risk)
        risk_order = ("low", "medium", "high", "critical")
        guarded_risk = max((fallback.risk, proposed_risk), key=risk_order.index)
        notes = self._safe_notes(parsed.get("notes"))
        if guarded_risk != proposed_risk:
            notes.append("Riesgo mínimo de reglas conservado ante propuesta neuronal.")
        signals = SignalPacket(
            run_id=packet.run_id,
            intent=self._safe_intent(parsed.get("intent"), fallback.intent),
            tone=str(parsed.get("tone") or fallback.tone),
            urgency=self._safe_urgency(parsed.get("urgency"), fallback.urgency),
            risk=guarded_risk,
            pv7=self._safe_pv7(parsed.get("pv7"), fallback.pv7),
            notes=notes
            + [f"Señales generadas por Hipotálamo con proveedor {provider}."],
        )
        return self._save_and_return(
            packet.run_id, signals, current_mood, packet.user_input
        )

    @staticmethod
    def apply_qualia_signals(
        signals: SignalPacket,
        qualia_signals: list[dict[str, Any]],
        threshold: float = 0.65,
    ) -> SignalPacket:
        """Modula señales de usuario con señales internas Qualia sin reemplazar análisis primario."""
        relevant = [
            item
            for item in qualia_signals
            if isinstance(item, dict)
            and float(item.get("intensity") or 0.0) >= threshold
        ]
        if not relevant:
            return signals
        max_risk = max(float(item.get("risk") or 0.0) for item in relevant)
        max_urgency = max(float(item.get("urgency") or 0.0) for item in relevant)
        tone_hint = next(
            (str(item.get("tone_hint")) for item in relevant if item.get("tone_hint")),
            signals.tone,
        )

        risk = signals.risk
        urgency = signals.urgency
        if max_risk >= 0.85:
            risk = "critical"
        elif max_risk >= 0.70 and risk in {"low", "medium"}:
            risk = "high"
        elif max_risk >= 0.45 and risk == "low":
            risk = "medium"
        if max_urgency >= 0.70:
            urgency = "high"
        elif max_urgency >= 0.45 and urgency == "low":
            urgency = "medium"

        notes = list(signals.notes)
        notes.append(
            f"QualiaBus moduló señales internas: {len(relevant)} señal(es), riesgo={max_risk:.2f}, urgencia={max_urgency:.2f}."
        )
        return SignalPacket(
            run_id=signals.run_id,
            intent=signals.intent,
            tone=tone_hint or signals.tone,
            urgency=urgency,  # type: ignore[arg-type]
            risk=risk,  # type: ignore[arg-type]
            pv7=dict(signals.pv7),
            notes=notes,
            timestamp=signals.timestamp,
        )

    @staticmethod
    def preview_operational_need(
        signals: SignalPacket, *, occurrences: int, evidence_refs: list[str]
    ) -> tuple[SignalPacket, dict[str, Any]]:
        """Route bounded operational observations without learning or mood writes."""
        from triade.qualia.contracts import NeuronExperience
        from triade.qualia.router import QualiaRouter

        if (
            type(occurrences) is not int
            or not 3 <= occurrences <= 128
            or len(evidence_refs) != occurrences
            or any(
                not isinstance(ref, str)
                or len(ref) != 64
                or any(ch not in "0123456789abcdef" for ch in ref)
                for ref in evidence_refs
            )
            or len(set(evidence_refs)) != occurrences
        ):
            raise ValueError("invalid operational evidence")
        experience = NeuronExperience(
            run_id=signals.run_id,
            neuron_type="operational_diagnostic",
            source_type="runtime_metadata",
            observation="Se observó una incidencia recurrente.",
            extracted_pattern="Requiere evaluación independiente.",
            evidence_refs=list(evidence_refs),
            confidence=0.0,
            usefulness=0.7,
        )
        bundle = QualiaRouter().route(experience)
        signal = bundle.signal.to_dict()
        # Unauthenticated metadata can prompt investigation, not change the
        # primary risk, urgency, personality or confidence of the interaction.
        signal.update(risk=0.0, urgency=0.0, tone_hint=signals.tone)
        preview = Hypothalamus.apply_qualia_signals(signals, [signal])
        return preview, {
            "run_id": signals.run_id,
            "occurrences": occurrences,
            "evidence_refs": list(evidence_refs),
            "signal": signal,
            "source_authentication": "not_verified",
            "state_written": False,
            "learning_admitted": False,
        }

    @staticmethod
    def review_learning_proposal(
        signals: SignalPacket, decision: dict[str, Any]
    ) -> dict[str, Any]:
        """Return Central's disposition to Hypothalamus without side effects."""
        if (
            decision["route"]["run_id"] != signals.run_id
            or decision["safety"]["run_id"] != signals.run_id
        ):
            raise ValueError("cross-run learning feedback")
        if decision["proposal_allowed"] is not True:
            action = "defer"
        elif decision["capability_lookup"]["status"] == "compatible_definition":
            action = "review_existing_competence"
        elif decision["capability_lookup"]["status"] == "existing_requires_review":
            action = "review_existing_restrictions"
        elif decision["capability_lookup"]["status"] == "no_match":
            action = "review_new_design"
        else:
            action = "request_registry_evidence"
        return {
            "run_id": signals.run_id,
            "action": action,
            "safety_status": decision["safety"]["status"],
            "state_written": False,
            "execution_authorized": False,
            "learning_admitted": False,
        }

    def operational_rest(self) -> dict[str, Any]:
        """Observe worker rest separately from mood and user-facing risk."""
        return read_worker_rest(self._rest_db_path)

    def _annotate_operational_rest(self, signals: SignalPacket) -> None:
        sample = self.operational_rest()
        state = sample.get("state")
        if sample.get("status") not in {"observed", "review_due"}:
            return
        if state not in {"critical", "degraded", "observe_only", "recovering"}:
            return
        signals.notes.append(
            f"Metabolismo: descanso de despacho worker ({state}); "
            "señal operativa, no fatiga emocional ni autorización de ejecución."
        )

    def directed_curiosity(self) -> dict[str, Any]:
        return observe_curiosity(self._rest_db_path)

    def _save_and_return(
        self,
        run_id: str,
        signals: SignalPacket,
        previous_mood: EmotionalState | None,
        user_input: str = "",
    ) -> SignalPacket:
        self._annotate_operational_rest(signals)
        if os.getenv("TRIADE_DIRECTED_CURIOSITY") == "1":
            curiosity = self.directed_curiosity()
            if curiosity["state"] in {"review_candidate", "deferred_pressure"}:
                signals.notes.append(
                    f"Curiosidad cognitiva: {curiosity['state']}; "
                    "necesidad curricular, no autorización de ejecución."
                )
        if self.state_store is not None:
            # PV-14: Preparar cognitive snapshot para persistencia
            cognitive_data = {}
            if self._last_cognitive:
                cognitive_data = self._last_cognitive.to_dict()
            elif self._last_snapshot:
                cognitive_data = self._last_snapshot.to_dict()

            self.state_store.save(
                run_id,
                signals,
                previous=previous_mood,
                cognitive_snapshot=cognitive_data or None,
            )
            self._cached_mood = self.state_store.load_latest()
            try:
                self.state_store.learn_pattern(
                    text=user_input,
                    intent=signals.intent,
                    tone=signals.tone,
                    risk=signals.risk,
                    urgency=signals.urgency,
                )
            except (
                OSError,
                ImportError,
                RuntimeError,
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
            ):
                pass
        return signals

    def _analyze_rules(
        self, packet: InputPacket, mood: EmotionalState | None = None
    ) -> SignalPacket:
        text = packet.user_input.lower().strip()

        pattern = None
        if self.state_store is not None:
            try:
                pattern = self.state_store.recall_pattern(packet.user_input)
            except (
                OSError,
                ImportError,
                RuntimeError,
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
            ):
                pattern = None

        if pattern and float(pattern.get("confidence", 0)) >= 0.7:
            intent = str(pattern.get("intent", "conversation"))
            urgency = str(pattern.get("urgency", "medium"))
            risk = str(pattern.get("risk", "low"))
            tone = str(pattern.get("tone", "constructive"))
        else:
            urgency = (
                "high"
                if any(
                    word in text
                    for word in ["urgente", "ya", "rápido", "error", "falló"]
                )
                else "medium"
            )
            risk = (
                "medium"
                if any(
                    word in text
                    for word in [
                        "borrar",
                        "eliminar",
                        "credencial",
                        "token",
                        "contraseña",
                    ]
                )
                else "low"
            )

            if any(
                word in text
                for word in ["crea", "crear", "construye", "avanza", "actualiza"]
            ):
                intent = "build_or_update"
            elif any(word in text for word in ["analiza", "revisa", "audita"]):
                intent = "analyze"
            elif any(word in text for word in ["recuerda", "guarda", "memoria"]):
                intent = "memory"
            else:
                intent = "conversation"

            tone = self._mood_modulate_tone(mood)

        pv7 = {
            "humildad": 0.7,
            "generosidad": 0.7,
            "respeto": 0.8,
            "paciencia": 0.7,
            "templanza": 0.7,
            "caridad": 0.7,
            "diligencia": 0.8,
        }
        pv7 = self._mood_modulate_pv7(pv7, mood)

        notes = [
            "Señales generadas por reglas MVP.",
            "PV-7 inclinado hacia virtudes operativas.",
        ]
        if pattern and float(pattern.get("confidence", 0)) >= 0.7:
            notes.append(
                f"Patrón aprendido utilizado (confianza={float(pattern.get('confidence', 0)):.2f})."
            )
        if mood:
            notes.append(
                f"Mood activo: {mood.primary_emotion} (fatiga={mood.fatigue:.2f})"
            )

        return SignalPacket(
            run_id=packet.run_id,
            intent=intent,
            tone=tone,
            urgency=urgency,  # type: ignore[arg-type]
            risk=risk,  # type: ignore[arg-type]
            pv7=pv7,
            notes=notes,
        )

    def _mood_modulate_tone(self, mood: EmotionalState | None) -> str:
        if mood is None:
            return "constructive"
        if mood.fatigue > 0.6:
            return "cautious"
        if mood.primary_emotion in ("anxious", "withdrawn"):
            return "cautious"
        if mood.primary_emotion == "positive" and mood.valence > 0.4:
            return "encouraging"
        if mood.primary_emotion in ("engaged", "excited"):
            return "constructive"
        return "constructive"

    def _mood_modulate_pv7(
        self, base: dict[str, float], mood: EmotionalState | None
    ) -> dict[str, float]:
        if mood is None:
            return base
        mod = MOOD_PV7_MODULATION.get(mood.primary_emotion, {})
        result = dict(base)
        for key, factor in mod.items():
            if key in result:
                clamped = max(0.0, min(1.0, result[key] * factor))
                result[key] = clamped
        return result

    @staticmethod
    def _parse_model_json(text: str) -> dict[str, Any] | None:
        cleaned = text.strip()
        if "```" in cleaned:
            cleaned = cleaned.replace("```json", "```")
            parts = cleaned.split("```")
            cleaned = max(parts, key=len).strip()
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            cleaned = cleaned[start : end + 1]
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None

    @staticmethod
    def _safe_intent(value: Any, fallback: str) -> str:
        allowed = {"conversation", "build_or_update", "analyze", "memory"}
        return str(value) if str(value) in allowed else fallback

    @staticmethod
    def _safe_urgency(value: Any, fallback: Urgency) -> Urgency:
        allowed = {"low", "medium", "high"}
        return str(value) if str(value) in allowed else fallback  # type: ignore[return-value]

    @staticmethod
    def _safe_risk(value: Any, fallback: RiskLevel) -> RiskLevel:
        allowed = {"low", "medium", "high", "critical"}
        return str(value) if str(value) in allowed else fallback  # type: ignore[return-value]

    @staticmethod
    def _safe_pv7(value: Any, fallback: dict[str, float]) -> dict[str, float]:
        if not isinstance(value, dict):
            return fallback
        keys = [
            "humildad",
            "generosidad",
            "respeto",
            "paciencia",
            "templanza",
            "caridad",
            "diligencia",
        ]
        safe: dict[str, float] = {}
        for key in keys:
            try:
                candidate = value.get(key, fallback.get(key, 0.7))
                raw = (
                    float(candidate)
                    if not isinstance(candidate, bool)
                    else fallback.get(key, 0.7)
                )
                if not math.isfinite(raw):
                    raw = fallback.get(key, 0.7)
            except (TypeError, ValueError):
                raw = fallback.get(key, 0.7)
            safe[key] = max(0.0, min(1.0, raw))
        return safe

    @staticmethod
    def _safe_notes(value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item) for item in value[:5]]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []
