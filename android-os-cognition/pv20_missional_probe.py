"""Bounded mission rehearsal; no native execution or production persistence."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from mobile_governor import admission
from pv18_formation_observation import observe

from triade.qualia.continuity import ContinuityEngine
from triade.qualia.contracts import NeuronExperience
from triade.qualia.qualia_packet import ContinuityChain, build_qualia_packet
from triade.qualia.router import QualiaRouter
from triade.qualia.store import QualiaStore


def rehearse(con, owner, reading, *, registry_path=None):
    base = {
        "scope": "isolated_missional_rehearsal",
        "native_calls": 0,
        "physical_device": False,
        "telemetry_authenticated": False,
        "learning_admitted": False,
        "production_memory_written": False,
        "execution_authorized": False,
    }
    gate = admission(reading)
    if gate["status"] != "PASS":
        return {**base, "status": "DEFERRED", "reason": gate["reason"]}
    formation = observe(con, owner, registry_path=registry_path)
    if formation["status"] != "PASS":
        return {**base, "status": "DEFERRED", "reason": formation["status"]}
    results = []
    for candidate in formation["candidates"]:
        decision = candidate["central_plan"]
        refs = decision["route"]["evidence_refs"]
        if (
            decision["proposal_allowed"] is not True
            or decision["execution_authorized"] is not False
            or candidate["behavior_certified"] is not False
            or candidate["educator_executed"] is not False
        ):
            raise ValueError("invalid candidate boundary")
        with TemporaryDirectory(prefix="pv20-mission-") as folder:
            db = Path(folder) / "observations.sqlite3"
            store = QualiaStore(db)
            continuity = ContinuityEngine(db)
            packets = []
            for stage, observation in (
                ("need", "Incidencias operativas observadas; requieren verificación."),
                ("plan", "Propuesta estructural preparada; competencia no demostrada."),
            ):
                run_id = decision["route"]["run_id"] + "-" + stage
                exp = NeuronExperience(
                    run_id=run_id,
                    mission=candidate["spec"]["mission"],
                    source_type="runtime_metadata",
                    observation=observation,
                    confidence=0.0,
                    evidence_refs=refs,
                )
                bundle = QualiaRouter().route(exp)
                if (
                    bundle.learning_candidate is not None
                    or bundle.storage_packet.promotion_status != "candidate"
                    or bundle.central_packet.status != "hypothesis"
                ):
                    raise ValueError("unverified observation promoted")
                store.persist_bundle(bundle)
                parent = packets[-1] if packets else None
                chain = continuity.build_chain(
                    packet_id="",
                    run_id=run_id,
                    parent_packet_id=parent.id if parent else "",
                    parent_run_id=parent.run_id if parent else "",
                )
                packet = build_qualia_packet(
                    run_id=run_id,
                    experience=exp.to_dict(),
                    continuity=ContinuityChain(**chain),
                    metadata={"signal": bundle.signal.to_dict()},
                )
                continuity.anchor(
                    packet_id=packet.id,
                    run_id=run_id,
                    chain_id=chain["chain_id"],
                    parent_packet_id=chain["parent_packet_id"],
                    summary_hash=sha256(observation.encode("utf-8")).hexdigest(),
                )
                packets.append(packet)
            receipt = store.record_crystal_comparison(packets[1], [packets[0]])
            report = QualiaStore(db).recover_crystal_comparison(
                receipt["candidate_id"], expected_digest=receipt["content_sha256"]
            )
            results.append(
                {
                    "reason": candidate["reason"],
                    "central_run_id": decision["route"]["run_id"],
                    "curriculum_status": candidate["education_curriculum"]["status"],
                    "feedback": decision["hypothalamus_feedback"]["action"],
                    "comparison_status": report["status"],
                    "history_window": report["crystal"]["history_window"],
                    "candidate_recovered": True,
                    "candidate_sha256": receipt["content_sha256"],
                    "independent_experiences": False,
                    "behavior_certified": False,
                    "education_executed": False,
                }
            )
    return {
        **base,
        "status": "PASS",
        "counts": formation["counts"],
        "results": results,
        "reuse_review_count": len(formation["reuse_reviews"]),
        "deferred_count": len(formation["deferred"]),
    }
