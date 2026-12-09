"""Observe local educational receipts without granting competence or dispatch."""

from pv31_independent_review import digest
from pv31_native_curriculum import STEPS, _contract, _encode, _intent, _path, _read

from triade.db import sqlite3
from triade.qualia.contracts import NeuronExperience
from triade.qualia.router import QualiaRouter


def observe(directory, host):
    base = {
        "scope": "pv35_resident_qualia_hypothesis",
        "model_calls": 0,
        "execution_authorized": False,
        "learning_admitted": False,
        "independent_native_attestation": False,
        "promotion_allowed": False,
        "production": False,
    }

    def allowed():
        return host.allowed() is True and host.foregroundPending() is False

    def blocked(reason):
        return {**base, "status": "BLOCKED", "reason": reason}

    try:
        if not allowed():
            return blocked("authority")
        path = _path(directory)
        if not path.is_file():
            return {**base, "status": "DEFERRED", "reason": "no_measurements"}
        if path.stat().st_size > 4 * 1024 * 1024:
            return blocked("storage_budget")
        with sqlite3.connect(
            path.as_uri() + "?mode=ro", uri=True, timeout=0.25
        ) as conn:
            conn.execute("BEGIN")
            contract = _contract()
            if conn.execute("SELECT record FROM curriculum_contract").fetchone() != (
                _encode(contract),
            ):
                return blocked("contract")
            records = _read(conn)
            pending = conn.execute(
                "SELECT idx,digest FROM curriculum_intent WHERE singleton=1"
            ).fetchone()
            index = len(records)
            if pending is not None and (
                index >= len(STEPS) or pending != (index, _intent(index, contract))
            ):
                return blocked("intent_integrity")
        if not allowed():
            return blocked("authority_changed")
        if not records and pending is None:
            return {**base, "status": "DEFERRED", "reason": "no_measurements"}
        phases = {
            phase: {"measured": 0, "correct": 0, "unscorable": 0}
            for phase in ("baseline", "assisted", "unassisted_repeat")
        }
        for record in records:
            report = record["report"]
            score = phases[report["phase"]]
            score["measured"] += 1
            score["correct"] += int(report["passed"])
            score["unscorable"] += int(report["observed"] is None)
        needs = []
        if pending is not None:
            needs.append("resolve_uncertain_turn")
        if any(score["unscorable"] for score in phases.values()):
            needs.append("improve_answer_contract")
        if index < len(STEPS):
            needs.append("complete_curriculum")
        else:
            needs.append("independent_curriculum_and_transfer_review")
        observation = {
            "completed": index,
            "total": len(STEPS),
            "phase_counts": phases,
            "receipts_sha256": digest(records),
            "pending_intent_sha256": pending[1] if pending else None,
            "needs": needs,
        }
        observation_sha = digest(observation)
        bundle = QualiaRouter().route(
            NeuronExperience(
                run_id="pv35-" + observation_sha,
                neuron_type="educator",
                mission="response_echo: observar mediciones residentes",
                source="pv35_resident_qualia",
                source_type="isolated_education_evidence",
                observation="; ".join(needs),
                extracted_pattern="; ".join(needs),
                confidence=0.0,
                risk="medium",
                evidence_refs=["sha256:" + observation_sha],
            )
        )
        if (
            bundle.central_packet.status != "hypothesis"
            or bundle.central_packet.validation_need != "verify_before_use"
            or bundle.storage_packet.promotion_status != "candidate"
            or bundle.learning_candidate is not None
            or not allowed()
        ):
            return blocked("qualia_or_authority")
        result = {
            **base,
            "status": "hypothesis_ready",
            "observation": observation,
            "observation_sha256": observation_sha,
            "central_review_required": True,
            "state_written": False,
        }
        return {**result, "hypothesis_sha256": digest(result)}
    except Exception:  # noqa: BLE001 - foreign host and evidence boundary
        return blocked("host_or_evidence")
