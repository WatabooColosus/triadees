"""Read-only Qualia preview over operational counts, not learned facts."""

from __future__ import annotations

from uuid import uuid4

from pv16_language_candidate import Evidence
from pv16_ontology_candidate import Rule
from pv16_qualia_candidate import observe
from pv18_formation_observation import MIN_OCCURRENCES
from pv18_formation_observation import observe as formation
from teaching_receipt_candidate import digest

from triade.core.contracts import MemoryPacket, SignalPacket
from triade.core.crystal import Crystal

_RULE = Rule(
    "runtime",
    "frecuencia",
    (("recurrente", "recurrent"), ("aislada", "isolated")),
)


def observe_runtime(con, owner: str) -> dict:
    report = formation(con, owner)
    base = {
        "status": report["status"],
        "scope": "account_operational_qualia_preview",
        "observations": [],
        "native_calls": 0,
        "source_authentication": "not_verified",
        "learning_admitted": False,
        "stable_memory_written": False,
        "persisted": False,
        "production_activated": False,
    }
    if report["status"] != "PASS":
        return base
    run_id = uuid4().hex
    # Counts are metadata-derived; frequency classification is a policy.
    for reason, count in sorted(report["counts"].items()):
        frequency = "recurrente" if count >= MIN_OCCURRENCES else "aislada"
        anchor = digest(
            {"reason": reason, "count": count, "window": report["observed"]}
        )
        result = observe(
            _RULE,
            run_id=run_id,
            subject="incidencia",
            evidence=(
                Evidence(anchor, "runtime", f"incidencia tiene frecuencia {frequency}"),
            ),
        )
        bundle = result["qualia"]
        central = bundle["central_packet"]
        storage = bundle["storage_packet"]
        if (
            central["status"] != "hypothesis"
            or storage["promotion_status"] != "candidate"
            or bundle["learning_candidate"] is not None
        ):
            raise RuntimeError("unverified observation promoted")
        base["observations"].append(
            {
                "reason": reason,
                "occurrences": count,
                "classification": result["candidate_answer"],
                "aggregate_sha256": anchor,
                "central_status": central["status"],
                "validation_need": central["validation_need"],
                "storage_status": storage["verification_status"],
            }
        )
    # Zero-confidence diagnostic context; no conversational state modified.
    crystal = Crystal().regulate(
        SignalPacket(run_id, "observe", "neutral", "low", "low"),
        MemoryPacket(run_id, confidence=0.0),
    )
    return {
        **base,
        "crystal_preview": crystal.q_crystal,
        "memory_confidence": 0.0,
        "crystal_history_updated": False,
        "observed": report["observed"],
    }
