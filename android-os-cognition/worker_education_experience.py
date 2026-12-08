"""Recover queued educational observations into an idempotent candidate chain.

The file lock coordinates cooperating Linux laboratory callers only.
Each Qualia packet is atomic; the three-packet chain is resumable, not atomic.
No promotion, learning admission, native authority or personal memory writes.
"""

import fcntl
import json
from hashlib import sha256

from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.core.crystal import Crystal
from triade.core.mobile_neuron_planning import plan_mobile_neuron
from triade.db import sqlite3
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience


def archive_education_review(educator, final_task_id):
    if educator.probe._check() is not None:
        return {"status": "deferred"}
    db = educator.plan.db
    lock_path = db.with_name(db.name + ".education.lock")
    with lock_path.open("ab") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "busy"}
        review = educator.review(final_task_id)
        final = educator._receipt(final_task_id)
        assisted_id = final["source"]["parent_id"]
        assisted = educator._receipt(assisted_id)
        ids = [assisted["source"]["parent_id"], assisted_id, final_task_id]
        bus = QualiaBus(db_path=db, allow_learning=False, archive_packets=True)
        bodega = Bodega(db_path=db)
        packets = []
        evidence_refs = []
        for task_id, report in zip(ids, review["reports"], strict=True):
            if educator.probe._check() is not None:
                return {"status": "deferred", "archived": len(packets)}
            receipt = educator._receipt(task_id)
            if receipt["report"] != report:
                raise ValueError("education receipt changed")
            observation = json.dumps(
                receipt, sort_keys=True, ensure_ascii=False, allow_nan=False
            )
            evidence = "sha256:" + sha256(observation.encode("utf-8")).hexdigest()
            run_id = "education-observation-" + task_id
            parent = packets[-1] if packets else None
            parent_id = parent.id if parent else ""
            with sqlite3.connect(db) as conn:
                rows = conn.execute(
                    "SELECT packet_id FROM experience_continuity WHERE run_id=? LIMIT 2",
                    (run_id,),
                ).fetchall()
            if len(rows) > 1:
                raise ValueError("duplicate educational observation")
            if rows:
                packet = bus.continuity.restore_packet(rows[0][0])
                if (
                    packet.experience["observation"] != observation
                    or packet.experience["source_type"] != "worker_education_lab"
                    or packet.continuity.parent_packet_id != parent_id
                    or packet.experience["evidence_refs"] != [evidence]
                ):
                    raise ValueError("archived education receipt mismatch")
            else:
                bodega.create_run(
                    InputPacket(
                        "Observación educativa sintética",
                        source="synthetic_lab",
                        run_id=run_id,
                    )
                )
                if educator.probe._check() is not None:
                    return {"status": "deferred", "archived": len(packets)}
                packet = bus.publish_qualia_packet(
                    NeuronExperience(
                        run_id=run_id,
                        neuron_type="educator",
                        source="queued_education",
                        source_type="worker_education_lab",
                        mission="Evaluar asistencia contextual en detección de eco.",
                        observation=observation,
                        confidence=0.0,
                        evidence_refs=[evidence],
                    ),
                    parent_packet_id=parent_id,
                    parent_run_id=parent.run_id if parent else "",
                    ingest_learning=False,
                )
            packets.append(packet)
            evidence_refs.append(evidence)
        if educator.probe._check() is not None:
            return {"status": "deferred", "archived": len(packets)}
        window = bus.continuity.restore_window(packets[-1].id, predecessors=2)
        crystal = Crystal().compare_experience_chain(
            window[0], window[1:], bus.continuity
        )
        central = None
        if not review["unassisted_passed"]:
            central = plan_mobile_neuron(
                db, evidence_refs=evidence_refs, reason="response_echo"
            )
        return {
            "status": "candidate_review",
            "packet_ids": [packet.id for packet in packets],
            "crystal": crystal,
            "central_review": central,
            "hypothalamus_signal": packets[-1].metadata["signal"],
            "bodega_candidate": packets[-1].metadata["storage_packet"],
            "assistance_improved": review["assistance_improved"],
            "unassisted_passed": review["unassisted_passed"],
            "learning_admitted": False,
            "promotion_allowed": False,
            "native_execution_attested": False,
        }
