"""Original scheduler and heartbeat run in a restricted packaged process."""

import subprocess
import sys
from pathlib import Path

import pytest

from triade.runtime.live_heartbeat import LiveHeartbeat

ROOT = Path(__file__).resolve().parents[1]


def test_injected_heartbeat_sample_persists(tmp_path):
    db = tmp_path / "pulse.db"
    heartbeat = LiveHeartbeat(db, available_ram_mb=lambda: 2048.5)
    assert heartbeat.pulse()["ram_available_mb"] == 2048.5
    assert LiveHeartbeat(db).snapshot()["cycle"] == 1
    assert LiveHeartbeat(db, available_ram_mb=lambda: 1536.0).pulse()["cycle"] == 2
    assert LiveHeartbeat(db).snapshot()["ram_available_mb"] == 1536.0


@pytest.mark.parametrize("sample", [float("nan"), float("inf"), -1, True])
def test_invalid_sample_does_not_refresh_heartbeat(tmp_path, sample):
    db = tmp_path / "pulse.db"
    heartbeat = LiveHeartbeat(db, available_ram_mb=lambda: 1000.0)
    heartbeat.pulse()
    before = heartbeat.snapshot()
    bad = LiveHeartbeat(db, available_ram_mb=lambda: sample)
    with pytest.raises(ValueError, match="RAM"):
        bad.pulse()
    assert bad.snapshot()["cycle"] == before["cycle"]
    assert bad.snapshot()["wall_timestamp"] == before["wall_timestamp"]


def test_packaged_scheduler_pulse_without_desktop_dependencies(tmp_path):
    package = tmp_path / "package"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "android-os-cognition/package_mobile.py"),
            str(ROOT),
            str(package),
            "--h14-cognitive",
        ],
        check=True,
        timeout=30,
    )
    script = """
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from triade.runtime.event_scheduler import EventDrivenScheduler
from triade.runtime.live_heartbeat import LiveHeartbeat

db = Path(sys.argv[2])
heartbeat = LiveHeartbeat(db, available_ram_mb=lambda: 2048.0)
clock = [0.0]
scheduler = EventDrivenScheduler(clock=lambda: clock[0], seed=1)
scheduler.add_job("pulse", heartbeat.pulse, interval_seconds=5, run_immediately=True)
assert scheduler.execute_due()[0]["result"]["cycle"] == 1
assert scheduler.execute_due() == []
clock[0] = 5.0
assert scheduler.execute_due()[0]["result"]["cycle"] == 2
assert LiveHeartbeat(db).snapshot()["cycle"] == 2
assert scheduler.snapshot()["jobs"]["pulse"]["run_count"] == 2
assert "psutil" not in sys.modules
assert not any(n.startswith("triade.learning") for n in sys.modules)
assert not any(n.startswith("triade.models.ollama") for n in sys.modules)
for name, module in list(sys.modules.items()):
    if name == "triade" or name.startswith("triade."):
        assert Path(module.__file__).resolve().is_relative_to(Path(sys.argv[1])), name
"""
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-c",
            script,
            str(package),
            str(tmp_path / "pulse.db"),
        ],
        cwd=tmp_path,
        check=True,
        timeout=30,
    )
