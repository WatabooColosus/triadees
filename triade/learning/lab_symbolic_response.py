"""Opt-in laboratory response executor for certified procedural neurons.

This path is deliberately restricted to test runs and exact known probe
contracts. It is not a general language model or a production capability.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from triade.core.contracts import OutputPacket
from triade.db import sqlite3
from triade.learning.evidence_bridge import LearningEvidenceBridge
from triade.learning.knowledge_probe import build_application_probe
from triade.learning.production_injection import (
    PRODUCTION_STATES,
    KnowledgeInjection,
    neural_learning_routing_enabled,
)
from triade.learning.retrieval import LearningRetriever
from triade.learning.symbolic_transfer import execute_symbolic_transfer
from triade.neurons.learning_router import NeuralLearningRouter


def try_symbolic_response(
    db_path: str | Path,
    packet: Any,
    injection: KnowledgeInjection,
    safety: Any,
    *,
    native_reporter: Any = None,
    native_admission: Any = None,
) -> OutputPacket | None:
    """Abstain unless a live certified route and independently checked rule exist."""
    if (
        os.getenv("TRIADE_LAB_SYMBOLIC_RESPONSE") != "1"
        or os.getenv("TRIADE_RUNTIME_SCOPE") != "test"
        or packet.source != "test"
        or safety.status != "approved"
        or safety.human_approval_required
        or not neural_learning_routing_enabled()
        or len(injection.injected_ids) != 1
        or injection.decision is None
    ):
        return None
    cid = injection.injected_ids[0]
    route = injection.neural_routes.get(cid)
    if route is None:
        return None
    try:
        router = NeuralLearningRouter(db_path)

        def route_is_current() -> bool:
            return any(
                r["assignment_id"] == route["assignment_id"]
                and r["neuron_id"] == route["neuron_id"]
                for r in router.active_routes({cid})
            )

        if not route_is_current():
            return None
        with sqlite3.connect(
            Path(db_path).absolute().as_uri() + "?mode=ro", uri=True
        ) as conn:
            row = conn.execute(
                """SELECT e.payload_json FROM neuron_education_events e
                JOIN neurons n ON n.id=e.neuron_id
                WHERE e.neuron_id=? AND n.status='active'
                  AND e.event_type='domain_certification_completed'
                  AND json_extract(e.payload_json,'$.candidate_id')=?
                ORDER BY e.id DESC LIMIT 1""",
                (route["neuron_id"], cid),
            ).fetchone()
        if row is None:
            return None
        cert = json.loads(row[0])
        if (
            cert.get("status") != "certified"
            or cert.get("competence_certified") is not True
            or cert.get("activated") is not True
        ):
            return None
        evidence = LearningEvidenceBridge(db_path).require_improvement(
            cert["evidence_id"]
        )
        if evidence.get("regression_report_id") != cert["regression_report_id"]:
            return None
        probe = build_application_probe(db_path, cid, packet.user_input)
        if probe is None or probe.question != packet.user_input:
            return None
        computed = execute_symbolic_transfer(
            LearningRetriever(db_path, allowed_states=PRODUCTION_STATES),
            query=packet.user_input,
            candidate_id=cid,
            run_id=packet.run_id + ":symbolic",
        )
        if computed["status"] != "COMPUTED_UNVERIFIED":
            return None
        response = json.dumps({"expression": computed["expression"]})
        if (
            str(computed["value"]) != probe.expected
            or not probe.evaluator(response)
            or not route_is_current()
        ):
            return None
        native_trace: dict[str, Any] = {}
        if native_reporter is not None:
            from dataclasses import asdict

            from triade.learning.lab_tool_output_gate import gate_tool_output

            from triade.learning.lab_native_admission import (
                NativeAdmission,
                run_serial_native_report,
            )

            raw = ""
            called = False
            admission = NativeAdmission(False, "admission_unavailable")
            execution = "not_admitted"

            def report(value: int) -> str:
                nonlocal called
                called = True
                return native_reporter(value)

            try:
                if native_admission is not None:
                    decision = native_admission()
                    if isinstance(decision, NativeAdmission):
                        admission = decision
                if admission.allowed and route_is_current():
                    admitted_slot, raw = run_serial_native_report(
                        report, computed["value"]
                    )
                    execution = "completed" if admitted_slot else "slot_busy"
            except (OSError, ValueError, RuntimeError, TimeoutError, TypeError):
                execution = "report_failed"
            gated = gate_tool_output(raw, verified_value=computed["value"])
            # Do not publish a tool result if the route was revoked during inference.
            if not route_is_current():
                return None
            native_trace = {
                "symbolic_native_report": {
                    "reporter_called": called,
                    "admission": asdict(admission),
                    "execution": execution,
                    "decision": asdict(gated),
                    "authoritative_result_source": "independent_rule_oracle",
                }
            }
        return OutputPacket(
            run_id=packet.run_id,
            response=response,
            actions_taken=["lab_symbolic_response", "independent_rule_oracle_pass"],
            memory_diff={
                "pending_persistence": True,
                "symbolic_receipt_id": computed["retrieval_receipt_id"],
                "symbolic_certification_id": cert["evaluation_id"],
                "symbolic_neuron_id": route["neuron_id"],
                "symbolic_model_inference": False,
                **native_trace,
            },
            status="ok",
            model_provider="symbolic",
            model_name="bounded-rule-executor",
            model_ok=False,
        )
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, RuntimeError):
        return None
