"""F1.6.2a: read-only metabolic need selection and Central advisory review."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_central_inline_probe import PublicationFixture
from metabolic_continuity import tick
from mobile_governor import admission
from pv26_central_maintenance import review_and_step

from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.core.crystal import Crystal


class ProposalTurn:
    """A planning-only turn. No queue insertion or execution is permitted."""

    def step(self):
        return {"status": "PROPOSED", "mission_verified": False}


def select_need(directory, cycle_id, host):
    base = {
        "status": "DEFERRED",
        "execution_authorized": False,
        "mission_verified": False,
        "candidate": None,
        "production": False,
    }
    try:
        if host is None or host.allowed() is not True:
            return {**base, "reason": "authority"}
        if host.foregroundPending() is not False:
            return {**base, "reason": "foreground"}
        reading = json.loads(str(host.readResources()))
        age = reading.get("ageMillis") if isinstance(reading, dict) else None
        if type(age) is not int or not 0 <= age <= 5000:
            return {**base, "reason": "telemetry"}
        decision = admission(reading)
        if decision["status"] != "PASS":
            return {**base, "reason": decision["reason"]}
    except Exception:  # noqa: BLE001 - foreign host failure denies planning
        return {**base, "reason": "host_unavailable"}
    db = Path(directory).resolve() / "metabolic.sqlite3"
    if type(cycle_id) is not int or cycle_id <= 0 or not db.is_file():
        return {**base, "reason": "missing_cycle"}
    try:
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as con:
            con.execute("PRAGMA query_only=ON")
            latest = con.execute("SELECT max(cycle_id) FROM metabolic_cycle").fetchone()
            if latest[0] != cycle_id:
                return {**base, "reason": "superseded_cycle"}
            rows = con.execute(
                "SELECT r.receipt_id FROM metabolic_receipts r "
                "JOIN metabolic_needs n ON n.need_id=r.need_id "
                "JOIN metabolic_cycle c ON c.cycle_id=r.cycle_id "
                "WHERE r.cycle_id=? AND n.cycle_id=c.cycle_id "
                "AND n.kind='health_check' AND n.status='completed' "
                "AND r.stage='verify' AND r.status='passed' "
                "AND c.status='completed'",
                (cycle_id,),
            ).fetchall()
            if len(rows) != 1 or not rows[0][0]:
                return {**base, "reason": "unverified_need"}
            receipt = rows[0][0]
    except sqlite3.Error:
        return {**base, "reason": "ledger_unavailable"}
    packet = InputPacket(
        "Verificar integridad del registro metabólico.",
        source="trusted_maintenance_host",
        context={"cycle_id": cycle_id, "receipt_id": receipt},
    )
    signals = SignalPacket(packet.run_id, "maintenance", "neutral", "low", "low")
    memory = MemoryPacket(packet.run_id)
    crystal = Crystal().regulate(signals, memory)
    review = review_and_step(ProposalTurn(), packet, signals, memory, crystal)
    if (
        review["status"] != "PROPOSED"
        or review.get("safety") != "approved"
        or review.get("run_id") != packet.run_id
    ):
        return {**base, "reason": "central_safety"}
    try:
        if host.allowed() is not True or host.foregroundPending() is not False:
            return {**base, "reason": "authority_changed"}
        current = json.loads(str(host.readResources()))
        age = current.get("ageMillis")
        if (
            type(age) is not int
            or not 0 <= age <= 5000
            or admission(current)["status"] != "PASS"
        ):
            return {**base, "reason": "resources_changed"}
    except Exception:  # noqa: BLE001 - foreign host failure denies planning
        return {**base, "reason": "host_unavailable"}
    return {
        **base,
        "status": "PROPOSED",
        "reason": "verified_health_need",
        "central_reviewed": True,
        "candidate": {
            "task_type": "pulse_check",
            "cycle_id": cycle_id,
            "receipt_id": receipt,
            "central_run_id": packet.run_id,
            "idempotency_key": "metabolic-verify:" + str(receipt),
        },
    }


class SensorFixture:
    def metabolicSensors(self):
        return json.dumps({"ram_available_mb": 4096, "thermal": 0})


def run(package):
    import metabolic_continuity

    expected = package / "metabolic_continuity.py"
    assert Path(metabolic_continuity.__file__).resolve() == expected.resolve()
    with TemporaryDirectory(prefix="f1-metabolic-direction-") as folder:
        root = Path(folder)
        healthy = PublicationFixture()
        assert select_need(root, 1, healthy)["reason"] == "missing_cycle"
        first = tick(root, SensorFixture())
        assert first["status"] == "PASS", first
        cycle = first["cycle_id"]
        db = root / "metabolic.sqlite3"
        before = db.read_bytes()
        proposed = select_need(root, cycle, healthy)
        assert proposed["status"] == "PROPOSED", proposed
        candidate = proposed["candidate"]
        assert (
            candidate["cycle_id"] == cycle and candidate["task_type"] == "pulse_check"
        )
        again = select_need(root, cycle, healthy)
        assert again["candidate"]["idempotency_key"] == candidate["idempotency_key"]
        assert not proposed["execution_authorized"] and not proposed["mission_verified"]
        for host in (
            PublicationFixture(allowed=False),
            PublicationFixture(foreground=True),
            PublicationFixture(reading={"ageMillis": 6000}),
            PublicationFixture(reading={"thermal": 4}),
            PublicationFixture(reading={"ramMiB": 1000}),
            PublicationFixture(reading={"batteryPercent": 20, "charging": False}),
        ):
            denied = select_need(root, cycle, host)
            assert denied["status"] == "DEFERRED" and denied["candidate"] is None
        assert db.read_bytes() == before
        second = tick(root, SensorFixture())
        assert second["status"] == "PASS", second
        assert select_need(root, cycle, healthy)["reason"] == "superseded_cycle"
        with closing(sqlite3.connect(db)) as con:
            con.execute(
                "UPDATE metabolic_receipts SET status='failed' "
                "WHERE cycle_id=? AND stage='verify'",
                (second["cycle_id"],),
            )
            con.commit()
        denied = select_need(root, second["cycle_id"], healthy)
        assert denied["reason"] == "unverified_need" and denied["candidate"] is None
        return {
            "status": "PASS",
            "scope": "real_lab_ledger_central_advisory_need_selection",
            "original_metabolic_coordinator": True,
            "read_only_selection": True,
            "stable_idempotency_key": True,
            "resource_and_authority_denials": 6,
            "superseded_and_invalid_receipts_denied": True,
            "execution_authorized": False,
            "native_sensor_fixture": True,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
