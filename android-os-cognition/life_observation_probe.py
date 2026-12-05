"""Original LifePulse observation tick with explicitly limited mobile adapters."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from triade.core.life_pulse import LifePulseEngine
from triade.db import sqlite3
from triade.memory.auto_identity_store import AutoIdentityStore


class MobileObservationPulse(LifePulseEngine):
    def _check_integrity(self):
        # Real SQLite checks, not an impersonation of TriadeRunner.doctor().
        with sqlite3.connect(self.db_path) as con:
            integrity = con.execute("PRAGMA quick_check").fetchone()[0]
            foreign_keys_ok = con.execute("PRAGMA foreign_key_check").fetchone() is None
            runs = con.execute("SELECT count(*) FROM runs").fetchone()[0]
        return {
            "ok": integrity == "ok" and foreign_keys_ok,
            "scope": "sqlite_observation_only",
            "sqlite": integrity,
            "foreign_keys_ok": foreign_keys_ok,
            "observed_runs": runs,
            "runner_doctor_connected": False,
        }

    def _evolve_identity_from(self, reflection):
        # Observation-only mobile policy: proposals never modify identity.
        return []

    def start(self):
        raise RuntimeError("Mobile observation probe has no background thread")


def certify(cache):
    with TemporaryDirectory(prefix="life-observation-", dir=cache) as folder:
        root = Path(folder)
        db = root / "life.sqlite3"
        AutoIdentityStore(db_path=db)
        with sqlite3.connect(db) as con:
            protected = (
                "identity_core",
                "auto_identity",
                "neurons",
                "semantic_documents",
            )
            before = {
                table: con.execute(f"SELECT * FROM {table}").fetchall()
                for table in protected
            }
        pulse = MobileObservationPulse(
            db_path=db,
            runs_dir=root / "runs",
            interval_seconds=60,
            reflection_limit=10,
            continuous_run_enabled=False,
            autonomy_level="observe_only",
        )
        first = pulse.tick()
        second = pulse.tick()
        assert first["status"] == second["status"] == "ok", second
        assert first["counters"]["cycles"] == 1
        assert second["counters"]["cycles"] == 2
        assert second["counters"]["reflection_checks"] == 2
        assert second["counters"]["thoughts_generated"] == 2
        assert second["integrity"]["ok"]
        assert second["integrity"]["observed_runs"] == 0
        assert second["continuous_runner"]["enabled"] is False
        assert second["continuous_runner"]["cycles"] == 0
        assert second["running"] is False
        assert second["auto_identity"]["status"] == "ok"
        assert second["trust_levels"]["status"] == "ok"
        assert second["emotional_state"]["status"] == "ok"
        assert second["reflection"]["observations"]
        assert second["reflection"]["neuron_proposals"]
        with sqlite3.connect(db) as con:
            after = {
                table: con.execute(f"SELECT * FROM {table}").fetchall()
                for table in protected
            }
        assert before == after
        return json.dumps(
            {
                "status": "PASS",
                "scope": "original_life_pulse_observation_tick",
                "cycles": 2,
                "reflection_checks": 2,
                "observed_runs": 0,
                "proposal_count": len(second["reflection"]["neuron_proposals"]),
                "protected_tables_unchanged": True,
                "runner_doctor_connected": False,
                "continuous_runner": False,
                "production_memory_connected": False,
            }
        )
