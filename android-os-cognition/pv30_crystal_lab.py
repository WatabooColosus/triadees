"""PV30.6: fuse evidence chains into a reviewable, non-promoted experience."""

import json
from hashlib import sha256

from pv30_creator_lab import read_candidate
from pv30_qualia_lab import interpret_education
from worker_education_consolidation import consolidate_cohort
from worker_education_consolidation import read_candidate as read_cohort_record

from triade.core.crystal import Crystal
from triade.qualia.continuity import ContinuityEngine


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _digest(value):
    return sha256(_encode(value).encode("utf-8")).hexdigest()


def fuse_experiences(educator):
    """Revalidate all chains and preserve failed as well as successful outcomes."""
    base = {
        "scope": "pv30_crystal_candidate",
        "learning_admitted": False,
        "promotion_allowed": False,
        "identity_updated": False,
        "stable_memory_written": False,
        "independent_verification_completed": False,
        "native_execution_attested": False,
    }
    lab = educator.plan
    qualia = interpret_education(educator)
    if qualia["status"] != "hypothesis_ready":
        return {**base, "status": qualia["status"]}
    candidate = read_candidate(lab)
    proposal_id = candidate["proposal_task_id"]
    cohort = consolidate_cohort(educator, proposal_id)
    if cohort["status"] != "candidate_recorded":
        return {**base, "status": cohort["status"]}
    record = read_cohort_record(lab.db, proposal_id)
    if (
        _digest(record) != cohort["sha256"]
        or record["review"]["sha256"] != qualia["observation"]["cohort_sha256"]
    ):
        raise ValueError("Crystal cohort identity mismatch")
    continuity = ContinuityEngine(lab.db)
    chains = []
    seen = set()
    cases = record["review"]["cases"]
    for case, chain in zip(cases, record["chains"], strict=True):
        if not lab._allowed() or educator.probe._check() is not None:
            return {**base, "status": "deferred"}
        ids = chain["packet_ids"]
        if chain["case_id"] != case["case_id"] or len(ids) != 3:
            raise ValueError("Crystal case chain mismatch")
        if len(set(ids)) != 3 or seen.intersection(ids):
            raise ValueError("duplicate experience")
        seen.update(ids)
        window = continuity.restore_window(ids[-1], predecessors=2)
        if [item.id for item in reversed(window)] != ids:
            raise ValueError("Crystal ancestry mismatch")
        final = educator._receipt(case["final_task_id"])
        assisted_id = final["source"]["parent_id"]
        assisted = educator._receipt(assisted_id)
        task_ids = [
            assisted["source"]["parent_id"],
            assisted_id,
            case["final_task_id"],
        ]
        for packet, task_id in zip(reversed(window), task_ids, strict=True):
            receipt = educator._receipt(task_id)
            if (
                packet.experience["observation"] != _encode(receipt)
                or packet.experience["evidence_refs"]
                != ["sha256:" + _digest(receipt)]
                or packet.run_id != "education-observation-" + task_id
            ):
                raise ValueError("Crystal observation provenance mismatch")
        comparison = Crystal().compare_experience_chain(
            window[0], window[1:], continuity
        )
        if (
            comparison["observation_anchors_matched"] is not True
            or comparison["learning_admitted"] is not False
            or comparison["stable_memory_written"] is not False
        ):
            raise ValueError("Crystal comparison contract changed")
        chains.append(
            {
                "case_id": case["case_id"],
                "packet_ids": ids,
                "chain_id": comparison["chain_id"],
                "contradiction_indications": comparison["contradiction_indications"],
                "coherence": comparison["coherence"],
            }
        )
    if len(seen) != 24 or len(chains) != 8:
        raise ValueError("incomplete Crystal experience window")
    if not lab._allowed() or educator.probe._check() is not None:
        return {**base, "status": "deferred"}
    if interpret_education(educator) != qualia:
        raise ValueError("Qualia changed during fusion")
    if read_cohort_record(lab.db, proposal_id) != record:
        raise ValueError("cohort changed during fusion")
    fusion = {
        **base,
        "status": "candidate_fused",
        "candidate_id": candidate["candidate_id"],
        "qualia_sha256": qualia["observation_sha256"],
        "cohort_sha256": record["review"]["sha256"],
        "cohort_record_sha256": cohort["sha256"],
        "chains": chains,
        "packet_count": len(seen),
        "scores": record["review"]["scores"],
        "regression_ids": record["review"]["regression_ids"],
        "transient_assistance_ids": record["review"]["transient_assistance_ids"],
        "needs": qualia["observation"]["needs"],
        "disposition": record["disposition"],
        "full_packet_authenticated": False,
        "bodega_admission": "candidate_only",
    }
    return {**fusion, "fusion_sha256": _digest(fusion)}
