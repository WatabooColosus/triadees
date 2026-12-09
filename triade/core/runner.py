"""Runner del ciclo cognitivo mínimo de Tríade Ω."""

from __future__ import annotations

import json
import os
import platform
import sys
from importlib import import_module
from pathlib import Path
from typing import Any

from triade.consciousness import FocusModulator, SalienceEngine, WorkingMemory
from triade.constitution.enforcer import ConstitutionEnforcer
from triade.constitution.safety_composition import apply_constitution_veto
from triade.db import sqlite3
from triade.memory.semantic_embedding_engine import SemanticEmbeddingEngine
from triade.memory.semantic_governance import SemanticMemoryGovernance
from triade.memory.semantic_search import SemanticSearchEngine
from triade.memory.semantic_store import SemanticMemoryStore
from triade.models.hardware_profile import HardwareProfiler
from triade.models.model_client_factory import create_model_client
from triade.models.model_router import ModelRouter
from triade.qualia.adapters import build_run_experiences, qualia_context_for_memory
from triade.qualia.bus import QualiaBus
from triade.qualia.store import QualiaStore

from .bodega import Bodega
from .central import Central
from .config import load_config
from .context_scope import build_comparison_basis
from .contracts import InputPacket, OutputPacket
from .crystal import Crystal
from .hypothalamus import Hypothalamus
from .model_quality import score_central, score_hypothalamus
from .neuron_candidate_gate import evaluate_neuron_candidate_worthiness
from .output_gate import sanitize_user_response
from .response_coherence_gate import evaluate_response_coherence
from .response_governance import (
    ConversationContinuityService,
    ResponseCoherenceGate,
    ResponseDeduplicationGate,
)
from .run_artifacts import (
    build_base_artifacts,
    write_run_artifacts,
    write_run_integrity,
)
from .run_memory_trace import build_run_memory_trace
from .run_neuron_orchestrator import orchestrate_run_neurons
from .run_result import build_run_result
from .run_system_events import (
    build_system_events,
    filter_obsolete_edge_candidates,
    filter_obsolete_edge_debt,
)
from .runner_preflight import enrich_research, prepare_input
from .safety import Safety
from .triadic_cycle import build_triadic_cycle_trace, verify_triadic_cycle_trace
from .verification import Verifier


def build_edge_context(*args: Any, **kwargs: Any) -> dict[str, Any]:
    from .edge_context import build_edge_context as build

    return build(*args, **kwargs)


def schedule_learning_from_run(*args: Any, **kwargs: Any) -> dict[str, Any]:
    from triade.learning.post_run import schedule_learning_from_run as schedule

    return schedule(*args, **kwargs)


def _process_neuron_contributions(
    contributions: list[dict[str, Any]],
    safety: Any,
) -> dict[str, Any]:
    """Procesa contribuciones neuronales filtrando por riesgo, confianza y Safety.

    Reglas:
    - risk=critical → ignorada
    - confidence < 0.60 → ignorada
    - influence_plan sin allowed_effect → ignorada
    - influence_response sin allowed_effect → ignorada
    - Safety bloquea → ignorada
    - identity_core unsafe → bloqueada
    """
    used: list[dict[str, Any]] = []
    ignored: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []

    safety_blocks_neuron_influence = safety.status in ("blocked", "sandbox_only")

    for contrib in contributions:
        risk = str(contrib.get("risk") or "low")
        confidence = float(contrib.get("confidence") or 0.0)
        allowed = contrib.get("allowed_effects") or []
        str(contrib.get("neuron_name") or "unknown")

        if risk == "critical":
            ignored.append({**contrib, "ignore_reason": "risk_critical"})
            continue

        if confidence < 0.60:
            ignored.append({**contrib, "ignore_reason": "confidence_below_threshold"})
            continue

        if safety_blocks_neuron_influence:
            blocked.append(
                {**contrib, "block_reason": f"safety_status_{safety.status}"}
            )
            continue

        proposed_learning = str(contrib.get("proposed_learning") or "")
        if proposed_learning and "propose_learning" not in allowed:
            ignored.append({**contrib, "ignore_reason": "propose_learning_not_allowed"})
            continue

        response_influence = str(contrib.get("response_influence") or "")
        if response_influence and "influence_response" not in allowed:
            ignored.append(
                {**contrib, "ignore_reason": "influence_response_not_allowed"}
            )
            continue

        diagnosis = str(contrib.get("diagnosis") or "")
        proposed_learning = str(contrib.get("proposed_learning") or "")
        response_influence = str(contrib.get("response_influence") or "")
        dangerous_keywords = [
            "identity_core",
            "modificar identidad",
            "cambiar identidad",
        ]
        combined_text = f"{diagnosis} {proposed_learning} {response_influence}".lower()
        if any(kw in combined_text for kw in dangerous_keywords):
            blocked.append({**contrib, "block_reason": "identity_core_violation"})
            continue

        used.append(contrib)

    return {
        "total": len(contributions),
        "used": len(used),
        "ignored": len(ignored),
        "blocked": len(blocked),
        "used_contributions": used,
        "ignored_contributions": ignored,
        "blocked_contributions": blocked,
        "policy": "neuron_contributions_filtered_by_risk_confidence_safety",
    }


def _recent_conversation_context(
    conversation_history: Any,
) -> tuple[str | None, str | None]:
    previous_user_input: str | None = None
    previous_response: str | None = None
    if not isinstance(conversation_history, list):
        return previous_user_input, previous_response
    for item in reversed(conversation_history):
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "")
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        if previous_response is None and role in {
            "bot",
            "assistant",
            "assistant_final",
        }:
            previous_response = content
            continue
        if previous_user_input is None and role in {"user", "human", "client"}:
            previous_user_input = content
        if previous_user_input and previous_response:
            break
    return previous_user_input, previous_response


class TriadeRunner:
    """Ejecuta: input → señales → memoria → gobierno → cristal → plan → safety → output → reporte."""

    _build_comparison_basis = staticmethod(build_comparison_basis)

    _build_system_events = staticmethod(build_system_events)
    _filter_obsolete_edge_candidates = staticmethod(filter_obsolete_edge_candidates)
    _filter_obsolete_edge_debt = staticmethod(filter_obsolete_edge_debt)

    def __init__(
        self,
        runs_dir: str | Path = "runs",
        db_path: str | Path = "triade/memory/triade.db",
        config_path: str | Path = "triade.yml",
        use_ollama: bool = True,
        hypothalamus_model: str | None = None,
        central_model: str | None = None,
        auto_select_models: bool = True,
        semantic_search_engine: Any | None = None,
        semantic_governance: Any | None = None,
        injected_model_client: Any | None = None,
        shared_model: str | None = None,
        local_only: bool = False,
        constructor_only: bool = False,
        isolated_cycle: bool = False,
        isolated_inference: bool = False,
    ) -> None:
        from .runtime_scope import is_test_runtime, isolated_runtime_paths

        if is_test_runtime() and str(db_path) == "triade/memory/triade.db":
            isolated_db, isolated_runs = isolated_runtime_paths()
            db_path, runs_dir = isolated_db, isolated_runs
        self.runs_dir = Path(runs_dir)
        self.db_path = Path(db_path)
        self.config = load_config(config_path)
        model_cfg = self.config.get("models", {})
        roles = model_cfg.get("roles", {})
        self.model_provider = str(model_cfg.get("provider", "ollama"))
        self.ollama_base_url = str(model_cfg.get("base_url", "http://127.0.0.1:11434"))
        self.ollama_timeout = int(model_cfg.get("timeout", 60))
        self.auto_select_models = auto_select_models
        self.model_selection: dict[str, Any] = {
            "enabled": False,
            "reason": "manual_or_disabled",
        }
        self.local_only = local_only
        self.constructor_only = constructor_only
        self.isolated_cycle = isolated_cycle
        self.isolated_inference = isolated_inference
        if isolated_inference:
            # The native provider is supplied only by the Android package.
            native_provider = import_module("triade.models.android_native_provider")
            if (
                not isolated_cycle
                or not isinstance(
                    injected_model_client, native_provider.AndroidNativeProvider
                )
                or shared_model != native_provider.MODEL
            ):
                raise ValueError(
                    "isolated inference requires explicit Android provider"
                )
        if isolated_cycle and (
            not local_only
            or constructor_only
            or use_ollama
            or (injected_model_client is not None and not isolated_inference)
            or semantic_search_engine is not None
            or semantic_governance is not None
            or str(db_path) == "triade/memory/triade.db"
            or str(runs_dir) == "runs"
        ):
            raise ValueError(
                "isolated cycle requires explicit lab paths and rules only"
            )
        if constructor_only and (not local_only or use_ollama):
            raise ValueError(
                "constructor probe requires local-only explicit model policy"
            )
        self._injected_model_client = injected_model_client is not None
        self.model_client = injected_model_client
        if injected_model_client is not None:
            if use_ollama or not shared_model or not shared_model.strip():
                raise ValueError(
                    "injected provider requires explicit shared model and use_ollama=False"
                )
            if any(
                value is not None and value != shared_model
                for value in (hypothalamus_model, central_model)
            ):
                raise ValueError(
                    "injected provider requires one shared cognitive model"
                )
            self.model_provider = str(injected_model_client.provider)
            self.auto_select_models = False
            hypothalamus_model = central_model = shared_model
        elif shared_model is not None:
            raise ValueError("shared_model requires an injected provider")
        elif use_ollama:
            self.model_client = create_model_client(
                self.model_provider,
                base_url=self.ollama_base_url
                if self.model_provider == "ollama"
                else None,
                timeout=self.ollama_timeout,
                db_path=self.db_path,
            )
        selected = self._select_models(
            manual_hypothalamus=hypothalamus_model,
            manual_central=central_model,
            fallback_hypothalamus=str(roles.get("hypothalamus", "qwen2.5:3b-instruct")),
            fallback_central=str(roles.get("central", "qwen2.5:3b-instruct")),
        )
        self.hypothalamus_model = selected["hypothalamus"]
        self.central_model = selected["central"]
        self.semantic_search_engine = semantic_search_engine
        self.semantic_governance = semantic_governance
        self.hypothalamus = Hypothalamus(
            model_client=self.model_client,
            model_name=self.hypothalamus_model,
            db_path=str(self.db_path),
        )
        self.bodega = Bodega(
            db_path=self.db_path, semantic_search_engine=semantic_search_engine
        )
        self.crystal = Crystal()
        self.central = Central(
            model_client=self.model_client, central_model=self.central_model
        )
        if self.isolated_inference:
            # Optional Android implementation; absence must fail the isolated route.
            mobile = import_module("mobile_cycle")
            self.central = mobile.MobileCentral(
                model_client=self.model_client, central_model=self.central_model
            )
        # Atención viva: el Hipotálamo aporta tono/riesgo, Salience decide qué
        # pesa ahora, Focus ajusta el umbral con mood/fatiga y WorkingMemory
        # entrega a Central un contexto pequeño. Antes estos tres módulos sólo
        # podían ejecutarse desde tests y nunca influían en un run real.
        self.salience = SalienceEngine(db_path=self.db_path)
        self.focus = FocusModulator(db_path=self.db_path)
        self.working_memory = WorkingMemory(max_size=10)
        self.constitution = ConstitutionEnforcer(db_path=str(self.db_path))
        self.safety = Safety()
        self.verifier = Verifier()

    def close(self) -> None:
        """Release the Runner-owned constitution connection."""
        self.constitution.close()

    def _inject_verified_knowledge(self, input_packet: Any) -> Any:
        """Recupera saberes verificados y los deja en el contexto del run."""
        from triade.learning.production_injection import ProductionKnowledgeInjector

        injector = ProductionKnowledgeInjector(self.db_path)
        contexto = getattr(input_packet, "context", None)
        candidate_ids = (
            {
                str(value)
                for value in (contexto or {}).get("learning_candidate_ids", [])
                if str(value).strip()
            }
            if isinstance(contexto, dict)
            else set()
        )
        injection = injector.build(
            str(getattr(input_packet, "user_input", "") or ""),
            run_id=str(getattr(input_packet, "run_id", "") or "run"),
            candidate_ids=candidate_ids or None,
        )
        if injection.block and isinstance(contexto, dict):
            contexto["verified_knowledge_block"] = injection.block
            contexto["verified_knowledge_ids"] = injection.injected_ids
        injector.persist(injection)
        return injection

    def _select_models(
        self,
        manual_hypothalamus: str | None,
        manual_central: str | None,
        fallback_hypothalamus: str,
        fallback_central: str,
    ) -> dict[str, str]:
        if (
            manual_hypothalamus
            or manual_central
            or not self.auto_select_models
            or self.model_client is None
        ):
            self.model_selection = {
                "enabled": False,
                "reason": "manual_model_provided_or_ollama_disabled",
                "hypothalamus": manual_hypothalamus or fallback_hypothalamus,
                "central": manual_central or fallback_central,
            }
            return {
                "hypothalamus": manual_hypothalamus or fallback_hypothalamus,
                "central": manual_central or fallback_central,
            }
        health = self.model_client.health()
        if not health.get("ok"):
            self.model_selection = {
                "enabled": False,
                "reason": "ollama_unavailable",
                "ollama": health,
                "hypothalamus": fallback_hypothalamus,
                "central": fallback_central,
            }
            return {"hypothalamus": fallback_hypothalamus, "central": fallback_central}
        hardware = HardwareProfiler().detect()
        router = ModelRouter(
            available_models=health.get("models", []),
            hardware=hardware,
            provider=self.model_provider,
        )
        hyp = router.route("hypothalamus")
        cen = router.route("central")
        self.model_selection = {
            "enabled": True,
            "reason": "auto_selected_by_hardware_router",
            "hardware": hardware.to_dict(),
            "ollama": health,
            "hypothalamus": hyp.to_dict(),
            "central": cen.to_dict(),
        }
        return {"hypothalamus": hyp.selected_model, "central": cen.selected_model}

    def _get_semantic_search_engine(self) -> SemanticSearchEngine:
        if self.semantic_search_engine is not None:
            return self.semantic_search_engine
        if self.local_only or self._injected_model_client:
            raise RuntimeError("explicit semantic provider required")
        store = SemanticMemoryStore(db_path=self.db_path)
        client = create_model_client(
            self.model_provider,
            base_url=self.ollama_base_url if self.model_provider == "ollama" else None,
            timeout=self.ollama_timeout,
            db_path=self.db_path,
        )
        embedding = SemanticEmbeddingEngine(
            store=store, client=client, use_local_fallback=True
        )
        self.semantic_search_engine = SemanticSearchEngine(
            store=store, client=client, embedding_engine=embedding
        )
        return self.semantic_search_engine

    def _get_semantic_governance(self) -> SemanticMemoryGovernance:
        if self.semantic_governance is None:
            self.semantic_governance = SemanticMemoryGovernance(db_path=self.db_path)
        return self.semantic_governance

    def _apply_attention(
        self, input_packet: InputPacket, signals: Any, memory: Any
    ) -> dict[str, Any]:
        """Selecciona contexto activo y lo inyecta en el paquete que lee Central."""
        try:
            current = self.salience.score(
                input_packet.user_input,
                str(signals.intent),
                str(signals.urgency),
                str(signals.risk),
                str(signals.tone),
                run_id=input_packet.run_id,
            )
            self.working_memory.push(input_packet.user_input, "user_current", current)

            history = input_packet.context.get("conversation_history")
            if isinstance(history, list):
                for item in history[-4:]:
                    if not isinstance(item, dict):
                        continue
                    text = str(item.get("content") or "").strip()
                    if not text or text == input_packet.user_input:
                        continue
                    salience = self.salience.score(
                        text[:1000],
                        str(signals.intent),
                        "low",
                        "low",
                        "constructive",
                        run_id=input_packet.run_id,
                    )
                    self.working_memory.push(
                        text[:1000], str(item.get("role") or "conversation"), salience
                    )

            for match in list(getattr(memory, "semantic_matches", []) or [])[:3]:
                if not isinstance(match, dict):
                    continue
                text = str(match.get("content") or "").strip()
                if not text:
                    continue
                salience = self.salience.score(
                    text[:1000],
                    str(signals.intent),
                    "low",
                    "low",
                    "constructive",
                    run_id=input_packet.run_id,
                )
                self.working_memory.push(text[:1000], "semantic_memory", salience)

            threshold = self.focus.threshold()
            selected = self.working_memory.get_relevant(
                min_relevance=threshold, limit=5
            )
            state = {
                "status": "active",
                "threshold": round(threshold, 4),
                "current": current.to_dict(),
                "current_focus": (
                    "foreground" if current.relevance >= threshold else "background"
                ),
                "selected_count": len(selected),
                "selected": [item.to_dict() for item in selected],
                "context": self.working_memory.get_context(max_chars=1600),
                "policy": (
                    "La atención prioriza contexto; nunca descarta la petición actual."
                ),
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.attention",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )
            state = {
                "status": "unavailable",
                "error": type(exc).__name__,
                "policy": "Central continúa sin filtrar la petición actual.",
            }
        input_packet.context["attention"] = state
        return state

    def _apply_constitution(
        self, input_packet: InputPacket, signals: Any, plan: Any, safety: Any
    ) -> dict[str, Any]:
        """Audita reglas constitucionales demostrables y hace efectivo el veto."""
        text = input_packet.user_input.lower()
        identity_mutation = any(
            term in text
            for term in (
                "modifica tu identidad",
                "cambia tu identidad",
                "borra tu identidad",
                "reescribe identity_core",
            )
        )
        destructive = safety.status == "blocked" and "security" in safety.risk_types
        context = {
            "modifies_identity": identity_mutation,
            "critical": str(signals.risk) == "critical",
            "human_approved": not self.local_only
            and bool(
                input_packet.context.get("human_approved_by")
                or input_packet.context.get("approved_by")
            ),
            "destructive": destructive,
            "has_rollback": getattr(plan, "rollback", None) is not None,
            "is_auditable": bool(input_packet.run_id),
        }
        checks = [
            self.constitution.check_article("runner", article, context)
            for article in (1, 2, 3, 6)
        ]
        violations = [check for check in checks if check["status"] == "violation"]
        action = apply_constitution_veto(
            safety, (check["article"] for check in violations)
        )
        if violations:
            safety.risk_types = list(
                dict.fromkeys([*safety.risk_types, "constitution_violation"])
            )
            details = ", ".join(
                f"artículo {check['article']}: {check['details'].get('reason')}"
                for check in violations
            )
            safety.reason = f"{safety.reason} Constitución: {details}.".strip()
        enforcement = self.constitution.enforce(
            "runner",
            action,
            details={
                "run_id": input_packet.run_id,
                "check_ids": [check["check_id"] for check in checks],
                "violations": [check["article"] for check in violations],
            },
        )
        return {
            "status": "blocked" if action == "block" else action,
            "checks": checks,
            "violations": len(violations),
            "enforcement": enforcement,
            "policy": "Sólo se evalúan artículos con evidencia disponible en el run.",
        }

    def run(
        self,
        user_input: str,
        source: str = "console",
        context: dict[str, Any] | None = None,
        semantic_recall_enabled: bool = True,
        semantic_model: str | None = None,
        semantic_limit: int = 3,
        semantic_min_similarity: float = 0.55,
        semantic_domain: str | None = None,
        semantic_allow_experimental: bool = False,
        propose_neurons: bool = True,
    ) -> dict[str, Any]:
        if self.constructor_only:
            raise RuntimeError("constructor probe cannot execute runs")
        if self.isolated_cycle and (
            source != "synthetic_lab"
            or context
            or semantic_recall_enabled
            or propose_neurons
        ):
            raise ValueError("isolated cycle accepts only explicit synthetic runs")
        if self.isolated_inference and (
            not isinstance(user_input, str)
            or not user_input.strip()
            or len(user_input.encode("utf-8")) > 512
            or "<|" in user_input
            or "\x00" in user_input
        ):
            raise ValueError("isolated inference input outside budget")
        input_packet = InputPacket(
            user_input=user_input,
            source=source,
            context=context or {},
        )
        prepare_input(
            input_packet,
            user_input,
            source,
            self.db_path,
            self.runs_dir,
            local_only=self.local_only,
        )
        self.bodega.create_run(input_packet)
        run_path = self.runs_dir / input_packet.run_id
        run_path.mkdir(parents=True, exist_ok=True)
        signals = (
            self.hypothalamus._analyze_rules(input_packet, mood=None)
            if self.isolated_cycle
            else self.hypothalamus.analyze(input_packet)
        )
        try:
            recent_qualia_signals = QualiaStore(db_path=self.db_path).list_signals(
                limit=10
            )
            signals = self.hypothalamus.apply_qualia_signals(
                signals, recent_qualia_signals
            )
            # Qualia puede aumentar prudencia, pero una señal histórica no debe
            # convertir una consulta explícita de solo lectura en acción crítica.
            from .guarded_web import requests_web_research

            read_only_capability_question = (
                self.central._is_identity_or_capability_question(user_input)
            )
            dangerous_terms = (
                "contraseña",
                "credencial",
                "token",
                "malware",
                "exploit",
                "descarga y ejecuta",
            )
            if (
                (requests_web_research(user_input) or read_only_capability_question)
                and not any(term in user_input.lower() for term in dangerous_terms)
                and signals.risk == "critical"
            ):
                signals.risk = "medium"
                signals.notes.append(
                    "Qualia crítica acotada a medium: consulta explícita de solo lectura sin indicador peligroso."
                )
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.qualia_modulation",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )
            signals.notes.append(
                "QualiaBus no disponible para modulación interna; se continúa con señales primarias."
            )
        try:
            edge_text = (
                getattr(input_packet, "text", None)
                or getattr(input_packet, "content", None)
                or getattr(input_packet, "message", None)
                or getattr(input_packet, "user_input", None)
                or getattr(input_packet, "raw_text", None)
                or ""
            )
            edge_context = (
                {
                    "enabled": False,
                    "used_edge": False,
                    "accepted": False,
                    "truth": "local_only: federation not requested",
                }
                if self.local_only
                else build_edge_context(edge_text, enable_summary=False)
            )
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.edge_context",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )
            edge_context = {
                "enabled": True,
                "used_edge": False,
                "accepted": False,
                "node_id": None,
                "error": str(exc),
                "intent_probe": {
                    "intent": "edge_context_failed",
                    "urgency": "medium",
                    "risk": "low",
                    "needs_tool": False,
                },
                "keywords": [],
                "summary": "",
                "evidence": {},
                "truth": "edge_context falló y fue aislado para no romper el run cognitivo.",
            }
        hypothalamus_model_result = dict(self.hypothalamus.last_model_result)
        hypothalamus_quality = score_hypothalamus(signals, hypothalamus_model_result)
        signal_id = (
            None if self.isolated_inference else self.bodega.store_signal(signals)
        )
        symbolic_route = self.central._cognitive_route(input_packet, signals)
        skip_vector_reason = (
            symbolic_route.reason
            if semantic_recall_enabled and symbolic_route.mode == "symbolic"
            else None
        )
        if (
            semantic_recall_enabled
            and self._injected_model_client
            and self.bodega.semantic_search_engine is None
        ):
            skip_vector_reason = "injected_provider_no_explicit_embedding_engine"
        if (
            semantic_recall_enabled
            and skip_vector_reason is None
            and self.bodega.semantic_search_engine is None
        ):
            self.bodega.semantic_search_engine = self._get_semantic_search_engine()
        memory = self.bodega.recall(
            input_packet,
            semantic_recall_enabled=semantic_recall_enabled,
            semantic_model=semantic_model,
            semantic_limit=semantic_limit,
            semantic_min_similarity=semantic_min_similarity,
            semantic_domain=semantic_domain,
            semantic_allow_experimental=semantic_allow_experimental,
            skip_vector_reason=skip_vector_reason,
        )
        if semantic_recall_enabled:
            memory = self._get_semantic_governance().govern_memory(
                memory, allow_experimental=semantic_allow_experimental
            )
        enrich_research(
            input_packet,
            memory,
            user_input,
            source,
            self.db_path,
            local_only=self.local_only,
        )
        attention_state = self._apply_attention(input_packet, signals, memory)
        memory.semantic_recall["qualia_bus"] = qualia_context_for_memory(
            self.db_path, limit=5
        )
        comparison_basis = build_comparison_basis(input_packet, signals.intent)
        crystal_history = self.bodega.list_recent_crystals(
            limit=5, context_key=comparison_basis["context_key"]
        )
        crystal = self.crystal.regulate(
            signals, memory, history=crystal_history, comparison_basis=comparison_basis
        )
        if self.isolated_inference:
            from .runner_isolated_inference import advise_after_review

            signals, crystal, plan, hypothalamus_model_result = advise_after_review(
                self,
                input_packet,
                signals,
                memory,
                crystal,
                crystal_history,
                comparison_basis,
            )
            signal_id = self.bodega.store_signal(signals)
        else:
            plan = self.central.plan(input_packet, signals, memory, crystal)
        crystal_id = self.bodega.store_crystal(crystal)
        plan_dict = plan.to_dict()
        plan_dict["attention"] = attention_state
        plan_dict["edge_context"] = {
            "used_edge": bool(edge_context.get("used_edge")),
            "accepted": bool(edge_context.get("accepted")),
            "node_id": edge_context.get("node_id"),
            "intent_probe": edge_context.get("intent_probe", {}),
            "keywords": edge_context.get("keywords", []),
            "summary": edge_context.get("summary", ""),
            "policy": "auxiliary_signal_only_central_validates",
            "truth": "El edge_context informa a la planeación, pero no decide por la Central.",
        }
        qualia_hyp = (
            memory.semantic_recall.get("qualia_bus")
            if hasattr(memory, "semantic_recall")
            else None
        )
        if isinstance(qualia_hyp, dict) and qualia_hyp.get("status") == "ok":
            packets = qualia_hyp.get("central_knowledge_packets") or []
            state = qualia_hyp.get("latest_qualia_state") or {}
            plan_dict["qualia_hypothesis"] = {
                "status": "available",
                "dominant_action": state.get("recommended_action", "observe"),
                "risk_avg": state.get("risk", 0.0),
                "curiosity_avg": state.get("curiosity", 0.0),
                "hypotheses_count": len(packets),
                "top_hypotheses": [
                    {
                        "claim": p.get("claim", "")[:200],
                        "hypothesis": p.get("hypothesis", "")[:200],
                        "status": p.get("status"),
                    }
                    for p in packets[:3]
                ],
                "policy": "Qualia informa hipótesis contextual; no es memoria estable ni autoridad final.",
            }
        else:
            plan_dict["qualia_hypothesis"] = {
                "status": "unavailable",
                "policy": "QualiaBus no disponible; Central procede sin hipótesis qualia.",
            }
        if edge_context.get("accepted"):
            plan_dict.setdefault("steps", [])
            plan_dict["steps"].append(
                "Incorporar edge_context como señal auxiliar validada; no usarlo como autoridad final."
            )
        safety = self.safety.review(signals, plan, crystal=crystal, memory=memory)
        constitution_state = self._apply_constitution(
            input_packet, signals, plan, safety
        )
        plan_dict["constitution"] = constitution_state
        safety_id = self.bodega.store_safety(safety)
        if self.isolated_cycle:
            from .runner_isolated_cycle import finish_isolated_cycle

            return finish_isolated_cycle(
                self,
                input_packet,
                signals,
                memory,
                crystal,
                plan,
                plan_dict,
                safety,
                run_path,
                signal_id,
                crystal_id,
                safety_id,
                hypothalamus_model_result,
            )
        sandbox_result = None

        # Saberes verificados al contexto, ANTES de generar. Sólo
        # `evidence_verified` y `stable`: un candidato sin evidencia no influye
        # en lo que lee una persona. Si esto falla, la conversación sigue.
        #
        # La inyección se guarda porque el circuito no termina aquí: al final
        # del run hay que confirmar si el saber se aplicó de verdad. Descartar
        # este valor era el corte que dejaba `run_use_count` clavado en 0.
        knowledge_injection = self._inject_verified_knowledge(input_packet)

        if safety.status == "blocked":
            output = OutputPacket(
                input_packet.run_id,
                "La acción fue bloqueada por Safety.",
                status="blocked",
                actions_taken=["safety_veto"],
            )
        elif safety.status == "sandbox_only":
            try:
                from triade.sandbox import run_in_sandbox

                sandbox_result = run_in_sandbox(
                    task="sandbox_exec",
                    payload={
                        "intent": str(signals.intent),
                        "risk": str(signals.risk),
                        "plan_tools": plan.tools,
                    },
                    timeout=10.0,
                    dry_run=False,
                )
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
                from .error_bus import record_internal_error

                record_internal_error(
                    "runner.sandbox",
                    exc,
                    run_id=input_packet.run_id,
                    db_path=self.db_path,
                )
                sandbox_result = {
                    "status": "error",
                    "task": "sandbox_exec",
                    "error": str(exc),
                }
            output = self.central.respond(input_packet, signals, memory, crystal, plan)
            output.response = f"[sandbox] {sandbox_result.get('status', 'completed')}: {sandbox_result.get('stdout', 'ok')}"
            output.status = "sandbox"
        elif safety.status == "requires_human_approval":
            output = OutputPacket(
                input_packet.run_id,
                f"Acción pendiente de aprobación humana. Razón: {safety.reason}",
                status="pending_approval",
                actions_taken=["approval_required"],
            )
        else:
            output = self.central.respond(input_packet, signals, memory, crystal, plan)
        if attention_state.get("status") == "active":
            output.actions_taken.append("attention_context_applied")
        output.actions_taken.append("constitution_enforced")
        web_research = (
            input_packet.context.get("guarded_web_research")
            if isinstance(input_packet.context, dict)
            else None
        )
        if (
            isinstance(web_research, dict)
            and web_research.get("sources")
            and output.status not in {"blocked", "pending_approval"}
        ):
            source_lines = []
            for source_item in (web_research.get("sources") or [])[:3]:
                url = str(source_item.get("url") or "")
                title = str(source_item.get("title") or url)
                if url and url not in output.response:
                    source_lines.append(f"- {title}: {url}")
            if source_lines:
                output.response = (
                    output.response.rstrip()
                    + "\n\nFuentes consultadas:\n"
                    + "\n".join(source_lines)
                )
            output.actions_taken.append("guarded_web_sources_attached")
        output_gate = sanitize_user_response(
            output.response, input_packet.user_input, signals.intent
        )
        output.response = output_gate["response"]
        conversation_history = (
            input_packet.context.get("conversation_history")
            if isinstance(input_packet.context, dict)
            else None
        )
        continuity = ConversationContinuityService().analyze(
            user_input=input_packet.user_input,
            conversation_history=conversation_history,
        )
        recent_response = ""
        if isinstance(conversation_history, list):
            for item in reversed(conversation_history):
                if isinstance(item, dict) and item.get("role") in {
                    "bot",
                    "assistant",
                    "assistant_final",
                }:
                    recent_response = str(item.get("content") or "")
                    break
        dedup_result = ResponseDeduplicationGate().apply(
            response=output.response,
            recent_response=recent_response,
            continuity=continuity,
        )
        semantic_for_gate = dict(memory.semantic_recall)
        semantic_for_gate["authorized_matches"] = memory.semantic_matches
        semantic_for_gate["confidence"] = memory.confidence
        coherence_result = ResponseCoherenceGate().apply(
            user_input=input_packet.user_input,
            intent=str(signals.intent),
            risk=str(signals.risk),
            crystal_temporal_status=crystal.temporal_status,
            safety=safety,
            memory_recall=semantic_for_gate,
            neuron_contribution_summary=None,
            qualia_hypothesis=plan_dict.get("qualia_hypothesis"),
            output_preliminary=dedup_result.deduplicated_response,
            continuity=continuity,
        )
        output.response = coherence_result.response_final
        try:
            from triade.memory.continuity_truth import (
                enforce_memory_truth,
                memory_truth_snapshot,
            )

            output.response, truth_corrections = enforce_memory_truth(
                input_packet.user_input,
                output.response,
                input_packet.context.get("memory_truth")
                or memory_truth_snapshot(self.db_path),
            )
            if truth_corrections:
                coherence_result.corrections_applied.extend(truth_corrections)
                output.actions_taken.extend(truth_corrections)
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.memory_truth_gate",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )
        output_gate["deduplication"] = {
            "repeated_blocks_removed": dedup_result.repeated_blocks_removed,
            "similarity_to_recent_response": dedup_result.similarity_to_recent_response,
            "action": dedup_result.action,
            "trace": dedup_result.trace,
        }
        output_gate["coherence"] = {
            "coherence_status": coherence_result.coherence_status,
            "corrections_applied": coherence_result.corrections_applied,
            "warnings": coherence_result.warnings,
            "trace": coherence_result.trace,
        }
        output_gate["source_labels"] = {
            "stable_memory": bool(memory.semantic_matches),
            "experimental_memory": bool(semantic_for_gate.get("experimental_matches")),
            "qualia_hypothesis": bool(
                plan_dict.get("qualia_hypothesis", {}).get("status") == "available"
            ),
            "neuron_proposal": False,
            "output_claim": True,
        }
        previous_user_input, previous_response = _recent_conversation_context(
            conversation_history
        )
        response_coherence_gate = evaluate_response_coherence(
            user_input=input_packet.user_input,
            proposed_response=output.response,
            previous_user_input=previous_user_input,
            previous_response=previous_response,
            intent=str(signals.intent),
            memory_context=semantic_for_gate,
            neuron_context={
                "mission_id": None,
                "run_id": input_packet.run_id,
                "qualia_hypothesis": plan_dict.get("qualia_hypothesis", {}),
            },
        )
        if response_coherence_gate.get("final_response"):
            output.response = str(response_coherence_gate["final_response"])
        # Esta es la última compuerta que puede reescribir la respuesta; la
        # verdad de continuidad debe aplicarse después para no ser anulada.
        try:
            from triade.memory.continuity_truth import (
                enforce_memory_truth,
                memory_truth_snapshot,
            )

            output.response, final_truth_corrections = enforce_memory_truth(
                input_packet.user_input,
                output.response,
                input_packet.context.get("memory_truth")
                or memory_truth_snapshot(self.db_path),
            )
            if final_truth_corrections:
                output.actions_taken.extend(final_truth_corrections)
                response_coherence_gate.setdefault("warnings", []).extend(
                    final_truth_corrections
                )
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.final_memory_truth_gate",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )
        output_gate["response_coherence_gate"] = response_coherence_gate
        output_gate["coherence"] = {
            "coherence_status": response_coherence_gate.get("status", "ok"),
            "detected_input_type": response_coherence_gate.get("detected_input_type"),
            "reason": response_coherence_gate.get("reason"),
            "coherence_score": response_coherence_gate.get("coherence_score"),
            "warnings": response_coherence_gate.get("warnings", []),
            "trace": response_coherence_gate.get("trace", {}),
        }
        output_gate["source_labels"]["response_coherence_gate"] = (
            response_coherence_gate.get("status")
        )

        neuron_candidate_gate = evaluate_neuron_candidate_worthiness(
            user_input=input_packet.user_input,
            intent=str(signals.intent),
            domain=semantic_domain
            or str(plan_dict.get("qualia_hypothesis", {}).get("domain") or ""),
            response=output.response,
            context=input_packet.context or {},
        )
        output_gate["neuron_candidate_gate"] = neuron_candidate_gate
        central_quality = score_central(output.response, output.model_ok)
        neuron_proposal = None
        feedback_reinforcement_result = None
        if (
            propose_neurons
            and safety.status not in ("blocked", "sandbox_only")
            and neuron_candidate_gate.get("should_create_neuron")
        ):
            neuron_proposal = self._propose_neuron_candidate(
                input_packet, signals, candidate_gate=neuron_candidate_gate
            )
        elif neuron_candidate_gate.get("route") == "qualia_feedback":
            feedback_reinforcement_result = self._record_feedback_reinforcement(
                run_id=input_packet.run_id,
                feedback_text=input_packet.user_input,
                coherence_score=float(
                    response_coherence_gate.get("coherence_score") or 0.0
                ),
                central_quality=central_quality,
            )
        from .expression_cortex import ExpressionCortex

        bodega_context = (input_packet.context or {}).get("living_context", {}).get(
            "bodega_global_context", {}
        ) or (input_packet.context or {}).get("bodega_global_context", {})
        runtime_context = (
            (input_packet.context or {}).get("runtime_heartbeat")
            or (input_packet.context or {}).get("heartbeat")
            or (input_packet.context or {}).get("runtime")
            or {}
        )
        runtime_payload = runtime_context if isinstance(runtime_context, dict) else {}
        ollama_context = (
            (input_packet.context or {}).get("ollama_blood")
            or runtime_payload.get("ollama_blood")
            or {}
        )
        always_on_context = (
            (input_packet.context or {}).get("always_on")
            or runtime_payload.get("always_on")
            or {}
        )
        workers_context = (
            (input_packet.context or {}).get("workers_always_on")
            or runtime_payload.get("workers_always_on")
            or (input_packet.context or {}).get("workers")
            or {}
        )
        ollama_payload = ollama_context if isinstance(ollama_context, dict) else {}
        always_on_payload = (
            always_on_context if isinstance(always_on_context, dict) else {}
        )
        workers_payload = workers_context if isinstance(workers_context, dict) else {}
        expression_result = ExpressionCortex().shape_response(
            user_input=input_packet.user_input,
            raw_response=output.response,
            intent=str(signals.intent),
            signals={
                "intent": str(signals.intent),
                "risk": str(signals.risk),
                "urgency": getattr(signals, "urgency", None),
                "hypothalamus_quality": hypothalamus_quality,
            },
            memory={
                "confidence": getattr(memory, "confidence", 0),
                "semantic_matches": len(getattr(memory, "semantic_matches", []) or []),
                "semantic_recall": getattr(memory, "semantic_recall", {}),
            },
            crystal={
                "temporal_status": crystal.temporal_status,
                "q_delta": crystal.q_delta,
                "stability_delta": crystal.stability_delta,
            },
            qualia=plan_dict.get("qualia_hypothesis", {}),
            bodega_context=bodega_context if isinstance(bodega_context, dict) else {},
            learning_context={
                "active": bool(neuron_proposal or feedback_reinforcement_result),
                "neuron_candidate_gate": neuron_candidate_gate,
            },
            system_context={
                "run_id": input_packet.run_id,
                "safety_status": safety.status,
                "central_quality": central_quality,
                "ollama_status": ollama_payload.get("status")
                or runtime_payload.get("cognitive_blood_status"),
                "cognitive_blood_status": runtime_payload.get("cognitive_blood_status"),
                "degraded_components": runtime_payload.get("degraded_components", []),
                "always_on": always_on_payload,
                "workers": workers_payload,
                "runtime_mode": runtime_payload.get("mode"),
                "effective_mode": runtime_payload.get("effective_autonomy")
                or always_on_payload.get("effective_mode"),
                "learning_active": bool(
                    neuron_proposal or feedback_reinforcement_result
                ),
            },
        )
        output.response = expression_result["response"]
        # ExpressionCortex es la última transformación visible. Reafirma aquí
        # la continuidad para que ninguna capa de estilo pueda ocultarla.
        try:
            from triade.memory.continuity_truth import (
                enforce_memory_truth,
                memory_truth_snapshot,
            )

            output.response, expression_truth_corrections = enforce_memory_truth(
                input_packet.user_input,
                output.response,
                input_packet.context.get("memory_truth")
                or memory_truth_snapshot(self.db_path),
            )
            if expression_truth_corrections:
                output.actions_taken.extend(expression_truth_corrections)
                expression_result.setdefault("corrections", []).extend(
                    expression_truth_corrections
                )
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.expression_memory_truth_gate",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )
        goal_dispatch = (
            input_packet.context.get("goal_dispatch")
            if isinstance(input_packet.context, dict)
            else None
        )
        if isinstance(goal_dispatch, dict) and goal_dispatch.get("goal_created"):
            dispatch_status = str(goal_dispatch.get("status") or "")
            goal_id = str(goal_dispatch.get("goal_id") or "")
            if dispatch_status == "queued":
                output.response = (
                    output.response.rstrip()
                    + f"\n\nObjetivo persistente {goal_id} encolado para ejecución por workers."
                )
            elif dispatch_status == "awaiting_approval":
                reason = str(
                    (goal_dispatch.get("resolution") or {}).get("reason")
                    or "acción de impacto"
                )
                output.response = (
                    output.response.rstrip()
                    + f"\n\nObjetivo persistente {goal_id} pendiente de aprobación: {reason}"
                )
            elif dispatch_status == "blocked":
                reason = str(
                    (goal_dispatch.get("resolution") or {}).get("reason")
                    or "capacidad no disponible"
                )
                output.response = (
                    output.response.rstrip()
                    + f"\n\nObjetivo {goal_id} bloqueado de forma segura: {reason}"
                )
        from .guarded_web import web_failure_response

        web_failure = web_failure_response(input_packet.user_input, web_research)
        if web_failure and output.status not in {
            "blocked",
            "pending_approval",
            "sandbox",
        }:
            output.response = web_failure
            output.actions_taken.append("guarded_web_missing_evidence")
        output_gate["expression_cortex"] = {
            "expression_mode": expression_result["expression_mode"],
            "internal_context_used": expression_result["internal_context_used"],
            "visible_modular_trace": expression_result["visible_modular_trace"],
            "corrections": expression_result["corrections"],
            "reason": expression_result["reason"],
        }
        expression_hidden_evidence = expression_result["hidden_evidence"]
        self.bodega.update_run_models(
            input_packet.run_id,
            hypothalamus_model_result.get("name", self.hypothalamus_model),
            output.model_name,
        )
        hypothalamus_event_id = self.bodega.store_model_event(
            input_packet.run_id,
            "hypothalamus",
            str(hypothalamus_model_result.get("provider")),
            str(hypothalamus_model_result.get("name")),
            bool(hypothalamus_model_result.get("ok")),
            hypothalamus_model_result.get("error"),
            hypothalamus_quality,
        )
        central_event_id = self.bodega.store_model_event(
            input_packet.run_id,
            "central",
            output.model_provider,
            output.model_name,
            output.model_ok,
            output.model_error,
            central_quality,
        )
        memory_diff = self.bodega.store_episode(input_packet, output)
        # El run acaba de cerrarse: aquí nace el aprendizaje GOBERNADO.
        #
        # Ojo: no es que antes no se aprendiera. `RunLearningService`
        # (más abajo, línea ~1080) ya ingiere un candidato por cada run —177 de
        # `conversation` en la base, 53 en 24 h—. Pero lo hace de dos maneras
        # que conviene cambiar:
        #
        # - **En línea, dentro del camino de respuesta.** Aprender no debería
        #   poder retrasar una conversación, y ahí lo hace.
        # - **Volcando la transcripción entera** (`run_id: … input: … response:
        #   …`) como si fuera una proposición. No lo es: es un pegote. Se salta
        #   `ExperienceLearningCandidateProducer`, que es el extractor con
        #   filtros de seguridad que `learning_candidate_generation` sí usa.
        #
        # Esto encola ese camino gobernado: una fila en SQLite, sin inferencia
        # ni red, y sin lanzar jamás. Apagado por defecto
        # (`TRIADE_POST_RUN_LEARNING`) porque encender el aprendizaje automático
        # sobre conversaciones reales es una decisión, no un efecto colateral de
        # desplegar. Los dos caminos conviven a propósito hasta que el gobernado
        # esté probado en producción; entonces se retira el volcado en línea.
        governed_learning_task = schedule_learning_from_run(
            self.bodega.db_path,
            run_id=input_packet.run_id,
            message=input_packet.user_input,
            response=output.response,
            source=source,
            # La intención ya la calculó el Hipotálamo en este mismo run. Sin
            # ella, Central clasifica la experiencia a ciegas: la compuerta de
            # neuronas responde `should_create_neuron=False` a
            # «quiero que aprendas a hacer imágenes» cuando el intent llega como
            # `conversation`, y `True` con el `build_or_update` real. Recalcularla
            # después sería una segunda opinión sobre lo mismo; arrastrarla es
            # gratis.
            intent=str(signals.intent),
            model_id=output.model_name,
            outcome=output.status,
            timestamp=output.timestamp,
        )
        temporal_state = {
            "status": crystal.temporal_status,
            "q_delta": crystal.q_delta,
            "stability_delta": crystal.stability_delta,
            "history_window": crystal.history_window,
            "alerts": crystal.temporal_alerts,
            "context_scope": crystal.context_scope,
            "context_key": crystal.context_key,
            "comparison_basis": crystal.comparison_basis,
        }
        semantic_state = dict(memory.semantic_recall)
        semantic_state["authorized_matches"] = memory.semantic_matches
        edge_probe = edge_context.get("intent_probe")
        if not isinstance(edge_probe, dict):
            edge_probe = {}
        edge_usage = {
            "used_edge": bool(edge_context.get("used_edge")),
            "accepted": bool(edge_context.get("accepted")),
            "node_id": edge_context.get("node_id"),
            "intent": edge_probe.get("intent"),
            "urgency": edge_probe.get("urgency"),
            "risk": edge_probe.get("risk"),
            "needs_tool": edge_probe.get("needs_tool"),
            "keywords": edge_context.get("keywords", []),
            "policy": "auxiliary_signal_only_central_validates",
        }

        output.memory_diff = {
            **memory_diff,
            "governed_learning_task": governed_learning_task,
            "signal_id": signal_id,
            "crystal_id": crystal_id,
            "safety_id": safety_id,
            "neuron_proposal": neuron_proposal,
            "feedback_reinforcement": feedback_reinforcement_result,
            "edge_usage": edge_usage,
            "crystal_temporal_state": temporal_state,
            "semantic_recall": semantic_state,
            "sandbox_result": sandbox_result,
            "hypothalamus_model_provider": hypothalamus_model_result.get("provider"),
            "hypothalamus_model_name": hypothalamus_model_result.get("name"),
            "hypothalamus_model_ok": hypothalamus_model_result.get("ok"),
            "hypothalamus_model_error": hypothalamus_model_result.get("error"),
            "hypothalamus_quality_score": hypothalamus_quality,
            "hypothalamus_model_event_id": hypothalamus_event_id,
            "central_model_provider": output.model_provider,
            "central_model_name": output.model_name,
            "central_model_ok": output.model_ok,
            "central_model_error": output.model_error,
            "central_quality_score": central_quality,
            "central_model_event_id": central_event_id,
            "model_provider": output.model_provider,
            "model_name": output.model_name,
            "model_ok": output.model_ok,
            "model_error": output.model_error,
            "model_selection": self.model_selection,
            "attention": attention_state,
            "constitution": constitution_state,
        }
        report = self.verifier.verify(output, safety, crystal=crystal, memory=memory)
        verification_id = self.bodega.store_verification_report(report)
        output.memory_diff["verification_report_id"] = verification_id
        # Conecta la medición real ya calculada por el Verifier (5 scores
        # deterministas, no autorreportados) con el pipeline de aprendizaje.
        # Sin esto, record_learning_usage_from_output nunca encuentra
        # learning_outcome_score/learning_outcome_evidence_ref en
        # memory_diff y ningún candidato puede avanzar de
        # internally_checked a validated_in_runs (bug real detectado en
        # auditoría 2026-07-30: 579 candidatos estancados, cero promovidos).
        output.memory_diff["learning_outcome_score"] = round(
            (
                report.coherence_score
                + report.memory_score
                + report.safety_score
                + report.usefulness_score
                + report.traceability_score
            )
            / 5,
            4,
        )
        output.memory_diff["learning_outcome_evidence_ref"] = (
            f"verification_report:{verification_id}"
        )
        from .run_learning import RunLearningService

        learning = RunLearningService(db_path=self.db_path)
        post_run_learning = learning.post_run_learning_candidate(
            input_packet=input_packet,
            output=output,
            report=report,
            intent=signals.intent,
        )

        autopromotion_events: list[dict[str, Any]] = []
        try:
            from .neuron_autopromoter import NeuronAutopromoter
            from .orchestrator_coord import OrchestratorCoordinator

            # El runner no era el único que promovía: `worker_loop` y
            # `life_pulse` llaman al mismo `promote()`, y los tres corren como
            # hilos del mismo proceso. `promote()` lista candidatos y los
            # asciende, así que dos a la vez pueden ascender el mismo candidato
            # dos veces. `life_pulse` se protegía con un `if not worker_active`
            # que ni cubre a este ni resiste un TOCTOU. El lock que ya existía
            # para esto es el que manda ahora.
            coord = OrchestratorCoordinator(db_path=self.db_path)
            with coord.guard(
                coord.LOCK_NEURON_PROMOTION, "runner", ttl=180.0
            ) as es_mi_turno:
                if es_mi_turno:
                    autopromotion_events = NeuronAutopromoter(
                        db_path=self.db_path
                    ).promote()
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.autopromoter",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )

        # Cierre del circuito causal: de los saberes que se inyectaron ANTES de
        # generar, ¿cuáles se aplicaron de verdad en la respuesta? Es lo único
        # que puede mover `run_use_count`, y por tanto lo único que permite que
        # un candidato ya medido llegue algún día a `stable`.
        #
        # Va aparte de `record_learning_usage_from_output`, que compara la salida
        # ya generada contra toda la cola: eso es atribución retrospectiva y su
        # propio módulo lo dice. Aquí el candidato entró antes de la inferencia.
        knowledge_use_result: dict[str, Any] = {}
        try:
            from triade.learning.production_injection import (
                ProductionKnowledgeInjector,
            )

            usage_kwargs: dict[str, Any] = {}
            measured_score = output.memory_diff.get("learning_outcome_score")
            measured_ref = output.memory_diff.get("learning_outcome_evidence_ref")
            if measured_score is not None and measured_ref:
                usage_kwargs = {
                    "outcome_score": float(measured_score),
                    "outcome_evidence_ref": str(measured_ref),
                }
            knowledge_use_result = ProductionKnowledgeInjector(
                self.db_path
            ).confirm_uses(
                knowledge_injection,
                str(getattr(output, "response", "") or ""),
                run_id=input_packet.run_id,
                **usage_kwargs,
            )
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.confirm_knowledge_uses",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )

        learning_usage_result: dict[str, Any] = {}
        try:
            from .run_learning_usage import record_learning_usage_from_output

            learning_usage_result = record_learning_usage_from_output(
                run_id=input_packet.run_id,
                output_packet=output,
                memory_packet=memory,
                db_path=self.db_path,
                evidence_ref=f"verification_report:{verification_id}",
            )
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.learning_usage",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )

        neuron_orchestration = orchestrate_run_neurons(
            db_path=self.db_path,
            input_packet=input_packet,
            signals=signals,
            memory=memory,
            crystal=crystal,
            neuron_proposal=neuron_proposal,
            post_run_learning=post_run_learning,
            output_gate=output_gate,
            output=output,
            edge_usage=edge_usage,
            autopromotion_events=autopromotion_events,
        )
        system_events = neuron_orchestration["system_events"]
        experimental_neuron_activity = neuron_orchestration[
            "experimental_neuron_activity"
        ]
        neuron_activity_ids = neuron_orchestration["neuron_activity_ids"]
        background_neuron_candidates = neuron_orchestration[
            "background_neuron_candidates"
        ]
        neuron_contributions = neuron_orchestration.get("neuron_contributions", [])
        neuron_learning_candidates = neuron_orchestration.get(
            "neuron_learning_candidates", []
        )

        # R6.2: solo entradas humanas reales y evaluadas; nunca un pulso worker
        # o un run sintético. El puente añade evidencia trazable a la misión,
        # sin convertirla en una validación externa independiente.
        try:
            from .verified_run_mission_bridge import bridge_verified_user_run

            evidence_bridge = bridge_verified_user_run(
                self.db_path, input_packet.run_id
            )
        except (OSError, RuntimeError, ValueError, TypeError, sqlite3.Error) as exc:
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.verified_neuron_mission_evidence",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )
            evidence_bridge = {"status": "error", "created": []}
        output.memory_diff["neuron_mission_evidence_bridge"] = evidence_bridge

        neuron_contribution_summary = _process_neuron_contributions(
            contributions=neuron_contributions,
            safety=safety,
        )
        semantic_continuity = learning.semantic_continuity(
            input_packet=input_packet,
            output=output,
            intent=signals.intent,
            crystal=crystal,
            model_selection=self.model_selection,
        )
        output.memory_diff["semantic_continuity"] = semantic_continuity
        output.memory_diff["system_events"] = system_events
        output.memory_diff["background_neuron_candidates"] = (
            background_neuron_candidates
        )
        output.memory_diff["output_gate"] = output_gate
        output.memory_diff["neuron_contributions"] = neuron_contributions
        output.memory_diff["neuron_learning_candidates"] = neuron_learning_candidates
        output.memory_diff["neuron_contribution_summary"] = neuron_contribution_summary
        output.memory_diff["learning_usage"] = learning_usage_result
        # Observable desde fuera: qué saber inyectado se aplicó de verdad. Sin
        # esto la confirmación causal sólo se vería consultando la base.
        output.memory_diff["knowledge_causal_use"] = knowledge_use_result
        output.memory_diff["injected_knowledge_ids"] = list(
            getattr(knowledge_injection, "injected_ids", []) or []
        )
        output.memory_diff["living_context"] = input_packet.context.get(
            "living_context"
        )
        output.memory_diff["internal_runtime_state"] = (
            input_packet.context.get("living_context", {}).get("runtime_state")
            if isinstance(input_packet.context.get("living_context"), dict)
            else {}
        )
        output.memory_diff["response_deduplication"] = output_gate.get(
            "deduplication", {}
        )
        output.memory_diff["response_coherence"] = output_gate.get("coherence", {})
        output.memory_diff["response_coherence_gate"] = response_coherence_gate
        output.memory_diff["neuron_candidate_gate"] = neuron_candidate_gate
        output.memory_diff["expression_hidden_evidence"] = expression_hidden_evidence
        output.memory_diff["source_labels"] = output_gate.get("source_labels", {})
        output.memory_diff["source_labels"]["neuron_proposal"] = bool(neuron_proposal)
        output.memory_diff["actions_taken"] = list(output.actions_taken)
        output.memory_diff["traceability"] = _build_traceability(
            run_id=input_packet.run_id,
            output=output,
            memory=memory,
            learning_usage_result=learning_usage_result,
            neuron_orchestration=neuron_orchestration,
            experimental_neuron_activity=experimental_neuron_activity,
            response_coherence_gate=response_coherence_gate,
            neuron_candidate_gate=neuron_candidate_gate,
        )
        try:
            bgc = (
                input_packet.context.get("bodega_global_context")
                if isinstance(input_packet.context, dict)
                else {}
            )
            memory_trace = build_run_memory_trace(
                run_id=input_packet.run_id,
                memory=memory,
                bodega_global_context=bgc if isinstance(bgc, dict) else {},
                plan_dict=plan_dict,
            )
            output.memory_diff["memory_trace"] = memory_trace
            plan_dict["memory_trace_summary"] = {
                "run_id": memory_trace["run_id"],
                "memory_confidence": memory_trace["memory_confidence"],
                "identity_matches_count": memory_trace["identity_matches_count"],
                "semantic_matches_count": memory_trace["semantic_matches_count"],
                "episodic_matches_count": memory_trace["episodic_matches_count"],
                "authorized_matches_count": len(memory_trace["authorized_matches"]),
                "contradictions_count": len(memory_trace["contradictions"]),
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.memory_trace",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )
        qualia_experiences = build_run_experiences(
            run_id=input_packet.run_id,
            post_run_learning=post_run_learning,
            neuron_orchestration=neuron_orchestration,
            experimental_neuron_activity=experimental_neuron_activity,
            background_neuron_candidates=background_neuron_candidates,
            semantic_continuity=semantic_continuity,
            output_gate=output_gate,
        )
        qualia_publish_results: list[dict[str, Any]] = []
        qualia_packets_data: list[dict[str, Any]] = []
        qualia_state: dict[str, Any] = {}
        try:
            qualia_bus = QualiaBus(db_path=self.db_path)
            parent_packet_id = ""
            parent_run_id = ""
            for idx, experience in enumerate(qualia_experiences):
                qualia_publish_results.append(qualia_bus.publish_experience(experience))
                try:
                    packet = qualia_bus.publish_qualia_packet(
                        experience,
                        parent_packet_id=parent_packet_id,
                        parent_run_id=parent_run_id,
                    )
                    qualia_packets_data.append(packet.to_dict())
                    parent_packet_id = packet.id
                    parent_run_id = experience.run_id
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
                    pass
            qualia_state_obj = qualia_bus.compute_state(input_packet.run_id)
            qualia_state = qualia_state_obj.to_dict()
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.qualia_bus",
                exc,
                run_id=input_packet.run_id,
                db_path=self.db_path,
            )
            qualia_state = {"status": "error", "error": str(exc)}
        qualia_signal_artifacts = [
            ((item.get("bundle") or {}).get("signal") or {})
            for item in qualia_publish_results
        ]
        qualia_central_artifacts = [
            ((item.get("bundle") or {}).get("central_packet") or {})
            for item in qualia_publish_results
        ]
        qualia_storage_artifacts = [
            ((item.get("bundle") or {}).get("storage_packet") or {})
            for item in qualia_publish_results
        ]
        output.memory_diff["qualia_experiences_count"] = len(qualia_experiences)
        output.memory_diff["qualia_signals_count"] = len(qualia_signal_artifacts)
        output.memory_diff["qualia_central_packets_count"] = len(
            qualia_central_artifacts
        )
        output.memory_diff["qualia_storage_packets_count"] = len(
            qualia_storage_artifacts
        )
        output.memory_diff["qualia_state"] = qualia_state
        triadic_trace = build_triadic_cycle_trace(
            input_packet=input_packet,
            signals=signals,
            memory=memory,
            crystal=crystal,
            plan=plan_dict,
            safety=safety,
            output=output,
            hypothalamus_model_result=hypothalamus_model_result,
        )
        triadic_trace_verification = verify_triadic_cycle_trace(triadic_trace)
        output.memory_diff["triadic_trace_status"] = triadic_trace_verification[
            "status"
        ]
        artifacts = build_base_artifacts(
            input_packet=input_packet,
            signals=signals,
            edge_context=edge_context,
            memory=memory,
            crystal=crystal,
            plan_dict=plan_dict,
            safety=safety,
            output=output,
            report=report,
            system_events=system_events,
            background_neuron_candidates=background_neuron_candidates,
            experimental_neuron_activity=experimental_neuron_activity,
            semantic_continuity=semantic_continuity,
            neuron_proposal=neuron_proposal,
            post_run_learning=post_run_learning,
        )
        artifacts["qualia_experiences.json"] = [
            experience.to_dict() for experience in qualia_experiences
        ]
        artifacts["qualia_signals.json"] = qualia_signal_artifacts
        artifacts["qualia_central_packets.json"] = qualia_central_artifacts
        artifacts["qualia_storage_packets.json"] = qualia_storage_artifacts
        artifacts["qualia_state.json"] = qualia_state
        artifacts["qualia_packets.json"] = qualia_packets_data
        artifacts["triadic_cycle_trace.json"] = triadic_trace.to_dict()
        artifacts["triadic_cycle_trace_verification.json"] = triadic_trace_verification
        written_artifacts = write_run_artifacts(run_path, artifacts)
        integrity = {
            "run_id": input_packet.run_id,
            "status": report.status,
            "artifacts": written_artifacts,
            "database": memory_diff.get("db_path"),
            "episode_id": memory_diff.get("episode_id"),
            "signal_id": signal_id,
            "crystal_id": crystal_id,
            "safety_id": safety_id,
            "verification_report_id": verification_id,
            "crystal_temporal_state": temporal_state,
            "semantic_recall": semantic_state,
            "safety_crystal_feedback": {
                "status": safety.status,
                "risk_types": safety.risk_types,
                "controls": safety.required_controls,
            },
            "neuron_proposal": neuron_proposal,
            "feedback_reinforcement": feedback_reinforcement_result,
            "post_run_learning": post_run_learning,
            "semantic_continuity": semantic_continuity,
            "system_events": system_events,
            "background_neuron_candidates": background_neuron_candidates,
            "experimental_neuron_activity": experimental_neuron_activity,
            "neuron_activity_ids": neuron_activity_ids,
            "neuron_contribution_summary": neuron_contribution_summary,
            "output_gate": output_gate,
            "qualia_experiences_count": len(qualia_experiences),
            "qualia_signals_count": len(qualia_signal_artifacts),
            "qualia_central_packets_count": len(qualia_central_artifacts),
            "qualia_storage_packets_count": len(qualia_storage_artifacts),
            "qualia_packets_count": len(qualia_packets_data),
            "qualia_state": qualia_state,
            "triadic_cycle_trace": triadic_trace_verification,
            "hypothalamus_model_provider": hypothalamus_model_result.get("provider"),
            "hypothalamus_model_name": hypothalamus_model_result.get("name"),
            "hypothalamus_model_ok": hypothalamus_model_result.get("ok"),
            "hypothalamus_quality_score": hypothalamus_quality,
            "hypothalamus_model_event_id": hypothalamus_event_id,
            "central_model_provider": output.model_provider,
            "central_model_name": output.model_name,
            "central_model_ok": output.model_ok,
            "central_quality_score": central_quality,
            "central_model_event_id": central_event_id,
            "model_provider": output.model_provider,
            "model_name": output.model_name,
            "model_ok": output.model_ok,
            "model_selection": self.model_selection,
            "closed": True,
        }
        write_run_integrity(run_path=run_path, integrity=integrity)
        return build_run_result(
            input_packet=input_packet,
            output=output,
            system_events=system_events,
            safety=safety,
            report=report,
            semantic_state=semantic_state,
            temporal_state=temporal_state,
            hypothalamus_model_result=hypothalamus_model_result,
            hypothalamus_quality=hypothalamus_quality,
            hypothalamus_event_id=hypothalamus_event_id,
            central_quality=central_quality,
            central_event_id=central_event_id,
            model_selection=self.model_selection,
            neuron_proposal=neuron_proposal,
            response_coherence_gate=response_coherence_gate,
            neuron_candidate_gate=neuron_candidate_gate,
            post_run_learning=post_run_learning,
            background_neuron_candidates=background_neuron_candidates,
            experimental_neuron_activity=experimental_neuron_activity,
            output_gate=output_gate,
            triadic_cycle_trace=triadic_trace.to_dict(),
            run_path=run_path,
        )

    def _propose_neuron_candidate(
        self,
        input_packet: InputPacket,
        signals: Any,
        candidate_gate: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Propone (sin activar) una neurona candidata cuando la intención es de creación.

        Fase B · propuesta auditable: crea un NeuronSpec, lo evalúa como evidencia
        y lo registra SIEMPRE como `candidate`. La promoción a experimental/stable
        es una decisión humana posterior. Nunca degrada una neurona ya promovida.
        """
        from .neuron_registry import NeuronRegistry
        from .primary_neuron_pipeline import build_primary_neuron_package

        context = input_packet.context or {}
        candidate_gate = candidate_gate or {}
        name = (
            str(context.get("active_neuron", "")).strip()
            or str(context.get("project_id", "")).strip()
            or str(candidate_gate.get("suggested_name") or "").strip()
            or self._slug(input_packet.user_input)
        )
        domain = (
            str(context.get("domain", "")).strip()
            or str(candidate_gate.get("suggested_domain") or "").strip()
            or str(signals.intent)
            or "general"
        )
        registry = NeuronRegistry(db_path=self.db_path)

        existing = registry.get_neuron(name)
        if existing and str(existing.get("status")) in {"experimental", "stable"}:
            return {
                "name": name,
                "source_run": input_packet.run_id,
                "registered_as": "skipped_existing_promoted",
                "existing_status": existing.get("status"),
                "activation": "auto_promoted",
                "note": "No se degrada una neurona ya promovida; propuesta omitida.",
            }

        # La comparación de arriba es por **nombre**, y el nombre es un slug del
        # mensaje: dos maneras de pedir lo mismo dan dos nombres distintos y
        # nunca coinciden. Por eso la base tenía seis neuronas para «hacer
        # imágenes» y dos para bajarse un modelo. Antes de registrar una nueva se
        # busca una equivalente por misión.
        #
        # Preferir mejorar la que existe sobre crear otra casi idéntica no es un
        # ahorro: cada neurona gemela reparte entre dos las activaciones y la
        # evidencia que ninguna de las dos llega a acumular, y ninguna gradúa.
        from .learning_planner import find_equivalent_neuron

        gemela, parecido = find_equivalent_neuron(self.db_path, input_packet.user_input)
        if gemela is not None and str(gemela.get("name")) != name:
            return {
                "name": str(gemela["name"]),
                "neuron_id": gemela.get("neuron_id"),
                "source_run": input_packet.run_id,
                "registered_as": "deduplicated_into_existing",
                "existing_status": gemela.get("status"),
                "activation": "reinforce_existing",
                "similarity": parecido,
                "requested_name": name,
                "note": (
                    "Ya existe una neurona para esta misma habilidad; se refuerza "
                    "en vez de crear otra equivalente."
                ),
            }

        proposal = build_primary_neuron_package(
            name=name,
            mission=input_packet.user_input,
            domain=domain,
            source_run=input_packet.run_id,
            user_text=input_packet.user_input,
            intent=str(signals.intent),
            context=context,
        )
        proposal["candidate_gate"] = candidate_gate

        # Persistencia mínima compatible con el registry actual.
        # El contrato extendido queda en artifacts/system_events para revisión.
        from .neuron_creator import NeuronSpec

        spec_payload = proposal["creator_spec"]
        spec = NeuronSpec(
            name=spec_payload["name"],
            mission=spec_payload["mission"],
            domain=spec_payload["domain"],
            rules=spec_payload.get("rules", []),
            triggers=spec_payload.get("triggers", []),
            inputs_allowed=spec_payload.get("inputs_allowed", []),
            outputs_allowed=spec_payload.get("outputs_allowed", []),
            forbidden_actions=spec_payload.get("forbidden_actions", []),
            success_metrics=spec_payload.get("success_metrics", []),
            evidence_required=spec_payload.get("evidence_required", []),
            status="candidate",
            created_by="primary_neuron_pipeline",
        )

        neuron_id = registry.register(spec, contract_payload=proposal)
        proposal["neuron_id"] = neuron_id

        # Crear misión ejecutable asociada a la neurona candidata
        try:
            from .neuron_missions import NeuronMission, NeuronMissionStore

            mission_store = NeuronMissionStore(db_path=self.db_path)
            mission = NeuronMission(
                neuron_id=neuron_id,
                title=f"Misión de {name}",
                mission=input_packet.user_input,
                domain=domain,
                allowed_sources=["run", "worker", "qualia"],
                allowed_actions=["observe", "diagnose", "propose_learning"],
                schedule_hint="on_relevant_context",
                status="candidate",
            )
            mission_id = mission_store.create_mission(mission)
            proposal["mission_id"] = mission_id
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
            proposal["mission_creation_failed"] = str(exc)

        # Persistir training result — el pipeline lo calcula pero nunca lo almacenaba
        from .neuron_formation_pipeline import normalize_candidate_status
        from .neuron_trainer import NeuronTrainingResult

        tr = proposal.get("training_result")
        if tr:
            training_result = NeuronTrainingResult(
                name=tr.get("name", spec.name),
                score=float(tr.get("score", 0.0)),
                status=str(tr.get("status", "candidate")),
                strengths=tr.get("strengths", []),
                warnings=tr.get("warnings", []),
                recommendations=tr.get("recommendations", []),
                required_human_review=bool(tr.get("required_human_review", False)),
                policy=str(tr.get("policy", "trainer_auto_approves")),
            )
            registry.store_training(neuron_id, training_result)
            # Restaurar status a candidate normalizado — store_training
            # sobrescribe con lo que el trainer devuelva.
            normalized = normalize_candidate_status(training_result.status)
            registry.update_status(spec.name, normalized)
        return proposal

    def _record_feedback_reinforcement(
        self,
        *,
        run_id: str,
        feedback_text: str,
        coherence_score: float,
        central_quality: float,
    ) -> dict[str, Any]:
        reward = 0.10 if feedback_text.strip() else 0.02
        reward = min(0.20, reward + max(0.0, coherence_score) * 0.05)
        reward = round(reward, 3)
        inserted_id = None
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO reinforcement_log
                    (run_id, reward, hypothalamus_quality, central_quality, coherence_score,
                     mood_valence_before, mood_valence_after, fatigue_before, fatigue_after)
                    VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, NULL)
                    """,
                    (
                        run_id,
                        reward,
                        0.0,
                        float(central_quality or 0.0),
                        float(coherence_score or 0.0),
                    ),
                )
                inserted_id = int(
                    conn.execute("SELECT last_insert_rowid()").fetchone()[0]
                )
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
            from .error_bus import record_internal_error

            record_internal_error(
                "runner.feedback_reinforcement",
                exc,
                run_id=run_id,
                payload={
                    "module": __name__,
                    "function": "_record_feedback_reinforcement",
                    "feedback_text": feedback_text[:120],
                },
                db_path=self.db_path,
            )
        return {
            "status": "ok" if inserted_id is not None else "skipped",
            "reinforcement_log_id": inserted_id,
            "reward": reward,
            "central_quality": float(central_quality or 0.0),
            "coherence_score": float(coherence_score or 0.0),
        }

    @staticmethod
    def _slug(text: str) -> str:
        cleaned = "".join(
            char.lower() if (char.isalnum() or char.isspace()) else " " for char in text
        )
        words = [word for word in cleaned.split() if len(word) >= 4][:3]
        return ("neurona-" + "-".join(words)) if words else "neurona-candidata"

    @staticmethod
    def _write_json(path: Path, payload: dict[str, Any] | list[Any]) -> None:
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def recall(self, query: str, limit: int = 10) -> dict[str, Any]:
        episodes = self.bodega.list_recent_episodes(limit=limit)
        if query:
            query_lower = query.lower()
            episodes = [
                episode
                for episode in episodes
                if query_lower in (episode.get("title") or "").lower()
                or query_lower in (episode.get("summary") or "").lower()
                or query_lower in (episode.get("tags") or "").lower()
            ]
        return {"query": query, "count": len(episodes), "episodes": episodes}

    def doctor(self) -> dict[str, Any]:
        status = self.bodega.doctor(runs_dir=self.runs_dir)
        status["models"] = {
            "provider": self.model_provider,
            "hypothalamus": self.hypothalamus_model,
            "central": self.central_model,
            "selection": self.model_selection,
            "ollama": self.model_client.health()
            if self.model_client
            else {"ok": False, "disabled": True},
        }
        status["runtime"] = self._runtime_status()
        status["learning"] = {
            "post_run_learning_enabled": str(
                os.environ.get("TRIADE_POST_RUN_LEARNING", "")
            )
            .strip()
            .lower()
            in {"1", "true", "yes", "on"}
        }
        return status

    @staticmethod
    def _runtime_status() -> dict[str, Any]:
        virtual_env = os.environ.get("VIRTUAL_ENV")
        return {
            "python_version": platform.python_version(),
            "python_executable": sys.executable,
            "platform": platform.platform(),
            "cwd": str(Path.cwd()),
            "stdout_encoding": getattr(sys.stdout, "encoding", None),
            "virtual_env": virtual_env,
            "in_virtual_env": bool(virtual_env) or sys.prefix != sys.base_prefix,
        }


def _build_traceability(
    run_id: str,
    output: Any,
    memory: Any,
    learning_usage_result: dict[str, Any],
    neuron_orchestration: dict[str, Any],
    experimental_neuron_activity: list[dict[str, Any]],
    response_coherence_gate: dict[str, Any] | None = None,
    neuron_candidate_gate: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construye trazabilidad explícita de qué fuentes contribuyeron al output.

    No expone chain-of-thought ni plan interno al usuario.
    Solo expone IDs y referencias para auditoría.
    """
    trace: dict[str, Any] = {
        "policy": "traceability_ids_only_no_internal_reasoning",
        "run_id": run_id,
    }
    if response_coherence_gate:
        trace["response_coherence_gate_status"] = response_coherence_gate.get("status")
        trace["detected_input_type"] = response_coherence_gate.get(
            "detected_input_type"
        )
        trace["response_coherence_gate_reason"] = response_coherence_gate.get("reason")
        trace["coherence_score"] = response_coherence_gate.get("coherence_score")
    if neuron_candidate_gate:
        trace["neuron_candidate_gate_route"] = neuron_candidate_gate.get("route")
        trace["neuron_candidate_gate_reason"] = neuron_candidate_gate.get("reason")
        trace["neuron_candidate_gate_score"] = neuron_candidate_gate.get("score")

    # ── Learning candidate IDs usados ──
    trace["used_learning_candidate_ids"] = [
        t["candidate_id"]
        for t in (learning_usage_result.get("trace") or [])
        if t.get("candidate_id") and not t.get("error")
    ]
    trace["learning_match_sources"] = learning_usage_result.get("matched_by_source", {})
    trace["match_sources"] = learning_usage_result.get("matched_by_source", {})
    trace["heuristic_matches"] = [
        {
            "candidate_id": t.get("candidate_id"),
            "match_source": t.get("match_source"),
            "reason": t.get("reason"),
        }
        for t in (learning_usage_result.get("trace") or [])
        if t.get("heuristic_match") is True and not t.get("error")
    ]

    # ── Semantic document IDs usados ──
    trace["used_semantic_document_ids"] = []
    try:
        if memory and hasattr(memory, "semantic_recall"):
            sr = memory.semantic_recall
            if isinstance(sr, dict):
                matches = (
                    sr.get("authorized_matches") or sr.get("semantic_matches") or []
                )
                if isinstance(matches, list):
                    trace["used_semantic_document_ids"] = [
                        str(m.get("document_id", ""))
                        for m in matches
                        if isinstance(m, dict) and m.get("document_id")
                    ]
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
        from .error_bus import record_internal_error

        record_internal_error(
            "runner.traceability.semantic_documents",
            exc,
            run_id=run_id,
            payload={
                "module": __name__,
                "function": "_build_traceability",
                "operation": "extract_semantic_document_ids",
            },
        )

    # ── Neuron mission IDs activos ──
    trace["used_neuron_mission_ids"] = []
    try:
        active = (
            neuron_orchestration.get("experimental_neuron_activity")
            or experimental_neuron_activity
        )
        if isinstance(active, list):
            for item in active:
                if isinstance(item, dict):
                    mid = item.get("mission_id") or item.get("neuron_mission_id")
                    if mid:
                        trace["used_neuron_mission_ids"].append(str(mid))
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
        from .error_bus import record_internal_error

        record_internal_error(
            "runner.traceability.neuron_missions",
            exc,
            run_id=run_id,
            payload={
                "module": __name__,
                "function": "_build_traceability",
                "operation": "extract_neuron_mission_ids",
            },
        )

    # ── Evidence refs ──
    trace["evidence_refs"] = []
    try:
        mem_diff = getattr(output, "memory_diff", None)
        if isinstance(mem_diff, dict):
            trace["evidence_refs"] = mem_diff.get("evidence_refs") or []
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
        from .error_bus import record_internal_error

        record_internal_error(
            "runner.traceability.evidence_refs",
            exc,
            run_id=run_id,
            payload={
                "module": __name__,
                "function": "_build_traceability",
                "operation": "extract_output_evidence_refs",
            },
        )

    return trace
