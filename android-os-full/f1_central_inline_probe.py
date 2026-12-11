"""F1.5.5a: Central reviews a fixed inline mission in an isolated lab."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_android_inline_probe import certify
from f1_central_native_probe import certify_central
from f1_worker_admission_probe import FixtureHost
from f1_worker_mission_probe import READING
from pv26_central_maintenance import review_and_step

from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore


class InlineTurn:
    """Adapt the existing fixed observation, never an arbitrary task or tool."""

    def __init__(self, root, host):
        self.root = root
        self.host = host
        self.calls = 0

    def step(self):
        self.calls += 1
        result = json.loads(certify(self.root, self.host))
        verified = (
            result.get("status") == "PASS"
            and result.get("canonical_completion") is True
            and result.get("same_thread") is True
        )
        return {
            "status": "PASS" if verified else "BLOCKED",
            "mission_verified": verified,
            "mission": result,
        }


class PublicationFixture(FixtureHost):
    """Simulated bridge; never evidence of a real native session."""

    def __init__(self, *, reading=None, **kwargs):
        super().__init__(**kwargs)
        self.reading = {**READING, "ageMillis": 0, **(reading or {})}
        self.published = 0

    def readResources(self):
        return json.dumps(self.reading)

    def publishWorkerProbeBundle(self, staged, target):
        if not self.allowed() or self.foregroundPending():
            return False
        source, destination = Path(staged), Path(target)
        assert source.parent == destination.parent
        assert source.is_dir() and not destination.exists()
        source.rename(destination)
        self.published += 1
        return True


def packets(*, source="trusted_maintenance_host", risk="low"):
    packet = InputPacket("Verificar integridad del registro metabólico.", source=source)
    signals = SignalPacket(packet.run_id, "maintenance", "neutral", "low", risk)
    memory = MemoryPacket(packet.run_id)
    return packet, signals, memory, Crystal().regulate(signals, memory)


def run(package):
    import pv26_central_maintenance

    expected = package / "pv26_central_maintenance.py"
    assert Path(pv26_central_maintenance.__file__).resolve() == expected.resolve()
    with TemporaryDirectory(prefix="f1-central-dispatch-") as folder:
        base = Path(folder)
        for label, args in (
            ("untrusted", packets(source="user")),
            ("high_risk", packets(risk="high")),
        ):
            root = base / label / "worker-probe-v1"
            host = PublicationFixture()
            turn = InlineTurn(root, host)
            result = review_and_step(turn, *args)
            assert result["status"] == "BLOCKED"
            assert not result["mission_verified"]
            assert turn.calls == host.published == 0
            assert not root.exists()
        root = base / "cross_run" / "worker-probe-v1"
        packet, signals, memory, crystal = packets()
        memory.run_id = "another-run"
        turn = InlineTurn(root, PublicationFixture())
        result = review_and_step(turn, packet, signals, memory, crystal)
        assert result["reason"] == "cross_run" and turn.calls == 0
        assert not root.exists()
        for label, host in (
            ("revoked", PublicationFixture(allowed=False)),
            ("foreground", PublicationFixture(foreground=True)),
            ("thermal", PublicationFixture(reading={"thermal": 4})),
            ("stale", PublicationFixture(reading={"ageMillis": 6000})),
        ):
            root = base / label / "worker-probe-v1"
            turn = InlineTurn(root, host)
            result = review_and_step(turn, *packets())
            assert result["plan_reviewed"] is True
            assert result["status"] == "BLOCKED" and not result["mission_verified"]
            assert host.published == 0 and not root.exists()
        root = base / "allowed" / "worker-probe-v1"
        host = PublicationFixture()
        turn = InlineTurn(root, host)
        result = review_and_step(turn, *packets())
        assert result["plan_reviewed"] and result["safety"] == "approved"
        assert result["status"] == "PASS" and result["mission_verified"]
        assert turn.calls == host.published == 1
        ident = result["maintenance"]["mission"]["task_id"]
        stored = AutonomousTaskStore(root / "queue.db").get(ident)
        assert stored["status"] == "completed"
        CanonicalTaskArtifacts(root, ident).verify()
        native_root = base / "traced" / "worker-probe-v1"
        traced_host = PublicationFixture()
        traced = json.loads(certify_central(native_root, traced_host))
        assert traced["status"] == "PASS" and traced["mission_verified"]
        traced_task = AutonomousTaskStore(native_root / "queue.db").get(
            traced["task_id"]
        )
        assert traced_task["payload"]["central_run_id"] == traced["central_run_id"]
        denied = json.loads(
            certify_central(
                base / "revoked-trace" / "worker-probe-v1",
                PublicationFixture(allowed=False),
            )
        )
        assert denied["status"] == "BLOCKED" and denied["task_id"] is None
        return {
            "status": "PASS",
            "central_run_identity_persisted": True,
            "scope": "isolated_central_review_and_inline_dispatch_fixture",
            "central_reviewed": True,
            "safety_reviewed": True,
            "canonical_completion": True,
            "policy_denial_cases": 3,
            "host_denial_cases": 4,
            "native_authority_authenticated": False,
            "full_worker_loop": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
