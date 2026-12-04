"""Servicios de aprendizaje y continuidad derivados de un run."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from triade.memory.semantic_continuity import SemanticContinuity

from .contracts import InputPacket
from .runtime_scope import source_alimenta_aprendizaje


class RunLearningService:
    """Encapsula persistencia candidate-only posterior al run."""

    def __init__(self, db_path: str | Path = "triade/memory/triade.db") -> None:
        self.db_path = Path(db_path)

    @staticmethod
    def _synthetic_source(source: str) -> bool:
        return not source_alimenta_aprendizaje(source)

    def semantic_continuity(
        self,
        *,
        input_packet: InputPacket,
        output: Any,
        intent: str,
        crystal: Any,
        model_selection: dict[str, Any],
    ) -> dict[str, Any]:
        if self._synthetic_source(input_packet.source):
            return {
                "status": "skipped",
                "mode": "semantic-continuity",
                "reason": "synthetic_runtime_activity_is_not_memory",
                "source": input_packet.source,
                "policy": {
                    "auto_consolidation": False,
                    "identity_core_modified": False,
                },
            }
        try:
            return SemanticContinuity(
                db_path=self.db_path, auto_ollama_embed=False
            ).ingest_run(
                run_id=input_packet.run_id,
                user_input=input_packet.user_input,
                response=output.response,
                source=input_packet.source,
                intent=intent,
                q_crystal=crystal.q_crystal,
                stability=crystal.stability,
                model_summary={
                    "central": {
                        "provider": output.model_provider,
                        "name": output.model_name,
                        "ok": output.model_ok,
                    },
                    "selection": model_selection,
                },
            )
        except (
            OSError,
            ImportError,
            RuntimeError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ) as exc:
            return {
                "status": "error",
                "mode": "semantic-continuity",
                "error": str(exc),
                "policy": {
                    "auto_consolidation": False,
                    "identity_core_modified": False,
                },
            }

    def post_run_learning_candidate(
        self,
        *,
        input_packet: InputPacket,
        output: Any,
        report: Any,
        intent: str,
    ) -> dict[str, Any]:
        from triade.learning.post_run import post_run_learning_enabled

        source_ref = f"run:{input_packet.run_id}"

        if self._synthetic_source(input_packet.source):
            return {
                "enabled": False,
                "mode": "candidate_only",
                "status": "skipped",
                "reason": "synthetic_runtime_activity_is_not_learning",
                "source_ref": source_ref,
            }

        if not post_run_learning_enabled():
            return {
                "enabled": False,
                "mode": "candidate_only",
                "status": "skipped",
                "reason": "post_run_learning_disabled",
                "source_ref": source_ref,
            }

        return {
            "enabled": True,
            "mode": "delegated_to_central_learning_planner",
            "status": "observed",
            "source_ref": source_ref,
            "policy": "central_is_the_learning_authority",
        }
