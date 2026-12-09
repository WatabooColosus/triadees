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


def native_probe(root, host):
    """Only positive native instrumentation owns the shared recovery record."""
    if not host.allowed() or host.foregroundPending() or not host.modelPresent():
        return _native_probe(root, host)
    from pv29_metabolic_owner import open_owner

    owner = open_owner(str(host.restLedgerPath()), int(host.elapsedMillis()))
    if not owner.reserve(
        int(host.elapsedMillis()),
        json.loads(str(host.readResources())),
        permitted=host.allowed() is True,
        foreground_pending=host.foregroundPending() is not False,
    ):
        return json.dumps(
            {
                "status": "DEFERRED",
                "reason": "shared_metabolic_recovery",
                "production": False,
                "native_execution_attested": False,
                "transport_calls": 0,
            }
        )
    success = False
    try:
        result = json.loads(_native_probe(root, host))
        success = result["status"] == "MEASURED"
    finally:
        owner.finish(int(host.elapsedMillis()), successful=success)
    return json.dumps(
        {**result, "shared_recovery": owner.snapshot(int(host.elapsedMillis()))}
    )


def _native_probe(root, host):
    """Fixed synthetic turn via the instrumentation-owned real transport."""
    base = {
        "scope": "android_native_runner_instrumentation",
        "production": False,
        "personal_memory_connected": False,
        "full_worker_loop": False,
        "native_execution_attested": False,
        "transport_calls": 0,
    }
    if not host.allowed() or host.foregroundPending():
        return json.dumps({**base, "status": "DEFERRED", "reason": "authority"})
    if not host.modelPresent():
        return json.dumps({**base, "status": "DEFERRED", "reason": "model_missing"})
    from tempfile import TemporaryDirectory

    baseline = connection_metrics()["open_connections"]
    before = int(host.getCalls())
    # Do not attach the synthetic cycle to personal memory or publish its text.
    with TemporaryDirectory(prefix="native-runner-", dir=str(root)) as directory:
        stage = Path(directory)
        db = stage / "runner.sqlite3"
        lab = RunnerMetabolicLab(
            transport=lambda system, prompt, limit: str(
                host.generate(system, prompt, limit)
            ),
            permitted=lambda: bool(host.allowed()),
            foreground_pending=lambda: bool(host.foregroundPending()),
            read_resources=lambda: json.loads(str(host.readResources())),
            runs_dir=stage / "runs",
            db_path=db,
            config_path=stage / "missing.yml",
            adaptive_rest=True,
        )
        try:
            result = lab.step("Hola")
        finally:
            lab.close()
        calls = int(host.getCalls()) - before
        if connection_metrics()["open_connections"] != baseline:
            raise RuntimeError("native Runner connection leak")
        if (
            not host.allowed()
            or host.foregroundPending()
            or result["status"] != "COMPLETED"
            or result.get("run_status") != "ok"
            or calls != 2
            or result.get("model_calls") != calls
        ):
            return json.dumps(
                {
                    **base,
                    "status": "DEFERRED"
                    if result["status"] == "DEFERRED" and calls == 0
                    else "NOT_VERIFIED",
                    "reason": result.get("reason") or "incomplete_native_cycle",
                    "transport_calls": calls,
                }
            )
        recovered = recover_isolated_cycle(db, Path(result["run_path"]))
        if recovered["status"] != "recovered":
            raise RuntimeError("native Runner recovery failed")
        if not host.allowed() or host.foregroundPending():
            return json.dumps(
                {**base, "status": "NOT_VERIFIED", "transport_calls": calls}
            )
        return json.dumps(
            {
                **base,
                "status": "MEASURED",
                "transport_calls": calls,
                "recovery": True,
                "elapsed_ms": result["elapsed_ms"],
                "rest_remaining_ms": result["rest_remaining_ms"],
                "native_transport_completed": True,
            }
        )
