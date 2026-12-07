"""Actual cross-process recovery of the existing PV-14 storage contract."""

import subprocess
import sys
from pathlib import Path

from triade.db import sqlite3
from triade.hypothalamus.vice_virtue import ALL_DIMENSIONS, ViceVirtueState


def test_full_vector_recovered_after_process_exit(tmp_path: Path) -> None:
    db = tmp_path / "pv14.db"
    source_root = Path(__file__).resolve().parents[1]
    script = """
import sys
sys.path.insert(0, sys.argv[1])
from triade.hypothalamus.vice_virtue import ALL_DIMENSIONS, ViceVirtueState

state = ViceVirtueState.from_dict(
    {name: i / 20 for i, name in enumerate(ALL_DIMENSIONS)}
)
state.init_db(sys.argv[2])
state.set_decay_rate("orgullo", 0.027)
state.save(run_id="synthetic-run")
state.save_snapshot(trigger_event="synthetic-test")
"""
    subprocess.run(
        [sys.executable, "-c", script, str(source_root), str(db)],
        check=True,
        timeout=30,
    )
    expected = {name: i / 20 for i, name in enumerate(ALL_DIMENSIONS)}
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT state_id, run_id FROM vice_virtue_state"
        ).fetchone()
        assert row is not None
        assert row["run_id"] == "synthetic-run"
        restored = ViceVirtueState.load(row["state_id"], conn)
        assert restored is not None
        assert restored.to_dict() == expected
        assert restored.to_full_dict()["decay_rates"]["orgullo"] == 0.027
        history = restored.get_history()
        assert len(history) == 1
        assert history[0]["trigger_event"] == "synthetic-test"
        assert restored.sin("orgullo") != 1 - restored.virtue("humildad")
