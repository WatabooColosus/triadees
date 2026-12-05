"""Original metabolic coordinator with native sensors, isolated acceptance only."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from triade.db import sqlite3
from triade.metabolism.contracts import MetabolicPolicy
from triade.metabolism.coordinator import MetabolicCoordinator
from triade.runtime.live_heartbeat import LiveHeartbeat


class AndroidSensors:
    def __init__(self, db, transport):
        self.db = db
        self.transport = transport

    def inspect(self):
        reading = json.loads(str(self.transport.metabolicSensors()))
        ram = float(reading["ram_available_mb"])
        thermal = int(reading["thermal"])
        if ram <= 0 or thermal < 0:
            raise RuntimeError("Native telemetry unavailable")
        with sqlite3.connect(self.db) as con:
            integrity = con.execute("PRAGMA quick_check").fetchone()[0]
        disk = shutil.disk_usage(self.db.parent).free
        return {
            "db": {"ok": integrity == "ok", "integrity": integrity},
            "disk": {"ok": disk > 64 * 1024**2, "free_bytes": disk},
            "memory": {"ok": ram >= 1536, "available_mb": ram},
            "resources": {
                "ok": ram >= 1536 and thermal < 3,
                "governor": {
                    "effective_mode": (
                        "observe_only" if ram >= 1536 and thermal < 3 else "cooldown"
                    ),
                    "source": "android_native_telemetry",
                },
            },
            "heartbeat": {
                "ok": LiveHeartbeat(self.db).snapshot().get("status") == "healthy"
            },
            "leases": {"ok": False, "scope": "not_connected"},
            "vital_chain": {"ok": False, "scope": "full_runner_not_connected"},
            "healthy": False,
        }


class AndroidMetabolicCoordinator(MetabolicCoordinator):
    def __init__(self, db, transport):
        super().__init__(db)
        self.transport = transport
        self.health = AndroidSensors(db, transport)
        self.policy.policy = MetabolicPolicy(
            enabled_kinds=frozenset({"health_check", "heartbeat"}),
            allowed_modes=("observe_only",),
        )
        self.configure(enabled=True, mode="observe_only")

    @staticmethod
    def _measure_rss_mb():
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
        raise RuntimeError("RSS unavailable")

    def _action_heartbeat(self):
        reading = json.loads(str(self.transport.metabolicSensors()))
        ram = float(reading["ram_available_mb"])
        if ram <= 0:
            return "failure", "native_ram_unavailable"
        result = LiveHeartbeat(self.db_path).pulse(ram)
        return "success", f"heartbeat_pulse_cycle_{result['cycle']}"


def run(cache, transport):
    with TemporaryDirectory(prefix="metabolic-probe-", dir=cache) as folder:
        db = Path(folder) / "metabolic.sqlite3"
        coordinator = AndroidMetabolicCoordinator(db, transport)
        cycle = coordinator.tick()
        heartbeat = LiveHeartbeat(db).snapshot()
        with sqlite3.connect(db) as con:
            stages = {
                row[0]
                for row in con.execute(
                    "SELECT stage FROM metabolic_signals WHERE cycle_id=? "
                    "AND signal_status='completed'",
                    (cycle["cycle_id"],),
                )
            }
            verified = con.execute(
                "SELECT count(*) FROM metabolic_receipts WHERE cycle_id=? "
                "AND stage='verify' AND status='passed'",
                (cycle["cycle_id"],),
            ).fetchone()[0]
            summary = json.loads(
                con.execute(
                    "SELECT summary_json FROM metabolic_cycle WHERE cycle_id=?",
                    (cycle["cycle_id"],),
                ).fetchone()[0]
            )
            orphan = con.execute(
                "INSERT INTO metabolic_cycle(started_at,status,mode) "
                "VALUES('2020-01-01','running','observe_only')"
            ).lastrowid
        recovered = coordinator.recovery.recover_interrupted_cycles()
        with sqlite3.connect(db) as con:
            recovery_state = con.execute(
                "SELECT status FROM metabolic_cycle WHERE cycle_id=?", (orphan,)
            ).fetchone()[0]
        expected = {
            "observe",
            "evaluate",
            "propose",
            "authorize",
            "execute",
            "verify",
            "consolidate",
        }
        assert cycle["status"] == "ok", cycle
        assert expected <= stages, stages
        assert heartbeat["status"] == "healthy", heartbeat
        assert heartbeat["ram_available_mb"] > 0
        assert verified == 2 and summary["failed"] == 0, summary
        assert any(row["cycle_id"] == orphan for row in recovered)
        assert recovery_state == "interrupted"
        return json.dumps(
            {
                "status": "PASS",
                "scope": "original_metabolic_coordinator_observe_only",
                "stages": sorted(expected),
                "verified_receipts": verified,
                "heartbeat": heartbeat,
                "recovery": recovery_state,
                "full_life_pulse": False,
                "workers_active": False,
                "autonomous_learning": False,
            }
        )
