"""Instrumentation-only Runner bridge; Java fixtures are not native inference."""

import json
from pathlib import Path

from runner_metabolic_lab import RunnerMetabolicLab

from triade.core.runner_isolated_recovery import recover_isolated_cycle
from triade.db import connection_metrics


def probe(root, host, transport):
    root = Path(str(root))
    if not root.is_dir() or any(root.iterdir()):
        raise ValueError("empty instrumentation root required")
    baseline = connection_metrics()["open_connections"]
    db = root / "runner.sqlite3"
    lab = RunnerMetabolicLab(
        transport=lambda system, prompt, limit: str(
            transport.generate(system, prompt, limit)
        ),
        permitted=lambda: bool(host.allowed()),
        foreground_pending=lambda: bool(host.foregroundPending()),
        read_resources=lambda: json.loads(str(host.readResources())),
        runs_dir=root / "runs",
        db_path=db,
        config_path=root / "missing.yml",
    )
    try:
        denied = lab.step("Hola")
        if denied["status"] != "DEFERRED" or int(transport.getCalls()) != 0:
            raise RuntimeError("denied turn attempted generation")
        # The instrumentation fixture supplies the explicit permit.
        host.enableFixture()
        good = lab.step("Hola")
        if (
            good["status"] != "COMPLETED"
            or good["run_status"] != "ok"
            or good["model_calls"] != 2
            or int(transport.getCalls()) != 2
        ):
            raise RuntimeError("shared Runner fixture turn failed")
        rest = lab.step("Hola")
        if rest.get("reason") != "rest" or int(transport.getCalls()) != 2:
            raise RuntimeError("rest gate failed")
    finally:
        lab.close()
    recovered = recover_isolated_cycle(db, Path(good["run_path"]))
    if recovered["status"] != "recovered":
        raise RuntimeError("Runner recovery failed")
    if connection_metrics()["open_connections"] != baseline:
        raise RuntimeError("Runner connection leak")
    return json.dumps(
        {
            "status": "PASS",
            "scope": "android_instrumentation_java_fixture",
            "canonical_runner": True,
            "model_calls": 2,
            "rest_gate": True,
            "recovery": True,
            "native_execution_attested": False,
            "full_worker_loop": False,
            "personal_memory_connected": False,
            "production": False,
        }
    )
