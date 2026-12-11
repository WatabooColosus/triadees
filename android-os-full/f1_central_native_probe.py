"""Fixed Central-directed native laboratory mission, no arbitrary task tools."""

import json
from pathlib import Path

from f1_android_inline_probe import certify
from pv26_central_maintenance import review_and_step

from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore


class CentralInlineTurn:
    def __init__(self, root, host, run_id):
        self.root = Path(str(root)).resolve()
        self.host = host
        self.run_id = run_id

    def step(self):
        result = json.loads(
            certify(self.root, self.host, central_run_id=self.run_id)
        )
        verified = (
            result.get("status") == "PASS"
            and result.get("canonical_completion") is True
            and result.get("central_run_id") == self.run_id
        )
        if verified:
            ident = result["task_id"]
            task = AutonomousTaskStore(self.root / "queue.db").get(ident)
            artifacts = CanonicalTaskArtifacts(
                self.root, ident, attempt=task["attempt"]
            )
            artifacts.verify()
            saved = json.loads(Path(task["result_ref"]).read_text())
            verified = (
                task["status"] == "completed"
                and task["payload"]["central_run_id"] == self.run_id
                and saved["central_run_id"] == self.run_id
            )
        return {
            "status": "PASS" if verified else "BLOCKED",
            "mission_verified": verified,
            "mission": result,
        }


def certify_central(root, host):
    packet = InputPacket(
        "Verificar integridad del registro metabólico.",
        source="trusted_maintenance_host",
    )
    signals = SignalPacket(packet.run_id, "maintenance", "neutral", "low", "low")
    memory = MemoryPacket(packet.run_id)
    crystal = Crystal().regulate(signals, memory)
    turn = CentralInlineTurn(root, host, packet.run_id)
    reviewed = review_and_step(turn, packet, signals, memory, crystal)
    mission = reviewed.get("maintenance", {}).get("mission", {})
    verified = (
        reviewed.get("mission_verified") is True
        and reviewed.get("plan_reviewed") is True
        and reviewed.get("safety") == "approved"
        and reviewed.get("run_id") == packet.run_id
        and mission.get("central_run_id") == packet.run_id
    )
    return json.dumps(
        {
            "status": "PASS" if verified else "BLOCKED",
            "central_run_id": packet.run_id,
            "central_reviewed": reviewed.get("plan_reviewed") is True,
            "safety_approved": reviewed.get("safety") == "approved",
            "mission_verified": verified,
            "task_id": mission.get("task_id"),
            "scope": "fixed_central_directed_inline_lab",
            "full_worker_loop": False,
            "production": False,
        }
    )
