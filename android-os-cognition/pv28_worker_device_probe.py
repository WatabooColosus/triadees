"""One bounded supervisor turn in the Android instrumentation profile."""

import json
import re
import time
from pathlib import Path

from worker_supervisor_lab import WorkerSupervisorLab

from triade.db import connection_metrics


def step(root, host, key):
    base = {
        "scope": "android_worker_instrumentation",
        "production": False,
        "full_worker_loop": False,
        "background_service": False,
        "model_calls": 0,
    }
    if not host.allowed() or host.foregroundPending():
        return json.dumps({**base, "status": "deferred", "reason": "authority"})
    if not re.fullmatch(r"pulse-[0-9]{1,8}", str(key)):
        raise ValueError("invalid fixture key")
    root = Path(str(root))
    if not root.is_dir() or root.is_symlink():
        raise ValueError("invalid instrumentation root")
    baseline = connection_metrics()["open_connections"]
    supervisor = WorkerSupervisorLab(
        db_path=root / "worker.sqlite3",
        host=host,
        read_resources=lambda: json.loads(str(host.readResources())),
        worker_id="android-worker-probe",
        clock=time.monotonic,
    )
    try:
        task = supervisor.submit_pulse(str(key))
        result = supervisor.poll()
        pulse = supervisor.snapshot()["last_persisted_observation"]
    finally:
        supervisor.stop()
    if connection_metrics()["open_connections"] != baseline:
        raise RuntimeError("worker connection leak")
    if not host.allowed() or host.foregroundPending():
        return json.dumps({**base, "status": "discarded"})
    return json.dumps(
        {
            **base,
            "status": result["status"],
            "task_id": task["task_id"],
            "cycle": pulse.get("cycle", 0),
            "native_telemetry_attested": False,
        }
    )
