"""PV30.8: recover and advance a bounded Central-directed laboratory cycle."""

from pv30_bodega_lab import find_need, read_memory, store_experience
from pv30_creator_lab import CAPABILITY, create_candidate, read_candidate
from pv30_educator_lab import advance_education
from pv30_qualia_lab import interpret_education
from pv30_trainer_lab import prepare_formation, read_formation

from triade.db import sqlite3


def _presence(lab):
    # Check actual durable state, not a mutable phase counter.
    with sqlite3.connect(lab.db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name IN ('pv30_creator_candidates',"
                "'pv30_formation_contracts','pv30_bodega_candidates')"
            )
        }
        creator = (
            "pv30_creator_candidates" in tables
            and conn.execute(
                "SELECT 1 FROM pv30_creator_candidates WHERE capability=?",
                (CAPABILITY,),
            ).fetchone()
            is not None
        )
        if not creator and len(tables - {"pv30_creator_candidates"}):
            raise ValueError("orphaned cycle state")
        return creator, tables


def advance_cycle(educator, run_id):
    """One explicit tick; no unbounded loop, native authority or promotion."""
    base = {
        "scope": "pv30_integrated_lab",
        "director": "central",
        "learning_admitted": False,
        "promotion_allowed": False,
        "execution_authorized": False,
        "native_execution_attested": False,
    }
    lab = educator.plan
    if not lab._allowed() or educator.probe._check() is not None:
        return {**base, "status": "deferred"}
    exists, tables = _presence(lab)
    if not exists:
        outcome = create_candidate(lab, [run_id])
        return {**base, "stage": "creator", "status": outcome["status"]}
    candidate = read_candidate(lab)
    if candidate["source_run_id"] != run_id:
        return {**base, "status": "blocked", "reason": "source_conflict"}
    base["candidate_id"] = candidate["candidate_id"]
    if "pv30_formation_contracts" not in tables:
        outcome = prepare_formation(lab)
        return {**base, "stage": "trainer", "status": outcome["status"]}
    read_formation(lab)
    if "pv30_bodega_candidates" not in tables:
        education = advance_education(educator)
        if education["status"] != "awaiting_independent_verification":
            return {
                **base,
                "stage": "educator",
                "status": education["status"],
                "case_id": education.get("case_id"),
                "phase": education.get("phase"),
            }
        outcome = store_experience(educator)
        return {**base, "stage": "bodega", "status": outcome["status"]}
    memory = read_memory(lab)
    qualia = interpret_education(educator)
    if qualia["status"] == "deferred":
        return {**base, "status": "deferred"}
    if (
        qualia["status"] != "hypothesis_ready"
        or qualia["observation_sha256"] != memory["fusion"]["qualia_sha256"]
    ):
        raise ValueError("cycle evidence changed")
    needs = memory["fusion"]["needs"]
    for need in needs:
        if find_need(lab, need) != [memory]:
            raise ValueError("cycle memory index mismatch")
    if not lab._allowed() or educator.probe._check() is not None:
        return {**base, "status": "deferred"}
    return {
        **base,
        "stage": "central_review",
        "status": "cycle_candidate_complete",
        "fusion_sha256": memory["fusion"]["fusion_sha256"],
        "packet_count": memory["fusion"]["packet_count"],
        "next_mission_candidates": needs,
        "disposition": memory["fusion"]["disposition"],
        "independent_verification_required": True,
    }
