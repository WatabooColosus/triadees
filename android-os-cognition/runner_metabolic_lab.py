"""Cooperative resource guard for the synthetic shared Runner.

This owns a single Runner and provider, with no native authority or service.
The callbacks are laboratory dependencies; a real host must enforce authority
and cancellation independently at the native boundary.
"""

import json
import time
from math import ceil
from threading import Lock

from mobile_governor import admission
from pv29_adaptive_rest import AdaptiveRest
from pv29_rest_ledger import RestLedger
from triade.models.android_native_provider import MODEL, AndroidNativeProvider

from triade.core.runner import TriadeRunner


class RunnerMetabolicLab:
    def __init__(
        self,
        *,
        transport,
        permitted,
        foreground_pending,
        read_resources,
        runs_dir,
        db_path,
        config_path,
        clock=time.monotonic,
        adaptive_rest=False,
        rest_ledger_path=None,
    ):
        self._transport = transport
        self._permitted = permitted
        self._foreground = foreground_pending
        self._resources = read_resources
        self._clock = clock
        self._gate = Lock()
        self._rest_until = 0.0
        if rest_ledger_path is not None and not adaptive_rest:
            raise ValueError("persistent rest requires adaptive mode")
        self._adaptive = AdaptiveRest() if adaptive_rest else None
        self._ledger = None
        self._calls = 0
        self._discarded = False
        self._reason = None
        self._closed = False
        if rest_ledger_path is not None:
            self._ledger = RestLedger(rest_ledger_path)
        try:
            if self._ledger is not None:
                self._ledger.restore(self._adaptive, self._clock())
            self._runner = TriadeRunner(
                runs_dir=runs_dir,
                db_path=db_path,
                config_path=config_path,
                use_ollama=False,
                local_only=True,
                isolated_cycle=True,
                isolated_inference=True,
                injected_model_client=AndroidNativeProvider(self._guarded_transport),
                shared_model=MODEL,
            )
        except BaseException:
            if self._ledger is not None:
                self._ledger.close()
            raise

    def _check(self):
        try:
            if self._permitted() is not True:
                return "permit"
            if self._foreground() is not False:
                return "foreground"
            reading = self._resources()
            age = reading.get("ageMillis") if isinstance(reading, dict) else None
            if type(age) is not int or not 0 <= age <= 5000:
                return "telemetry"
            if admission(reading)["status"] != "PASS":
                return "resources"
            if reading["ramMiB"] < 3072 or reading["thermal"] != 0:
                return "inference_resource_floor"
            if self._permitted() is not True:
                return "permit"
            if self._foreground() is not False:
                return "foreground"
        except Exception:  # noqa: BLE001 - foreign host boundary fails closed
            return "host_unavailable"
        return None

    def _guarded_transport(self, system, prompt, limit):
        reason = self._reason or self._check()
        if reason is not None or self._calls >= 2:
            self._reason = reason or "call_budget"
            self._discarded = self._calls > 0
            return json.dumps({"status": "FAIL"})
        self._calls += 1
        try:
            raw = self._transport(system, prompt, limit)
        finally:
            reason = self._check()
            if reason is not None:
                self._reason = reason
                self._discarded = True
        if self._discarded:
            return json.dumps({"status": "FAIL"})
        return raw

    def _recovery_snapshot(self, now):
        result = self._adaptive.snapshot(now)
        result["durable_across_restart"] = (
            self._ledger is not None and not self._ledger.failed
        )
        return result

    def step(self, text):
        base = {
            "scope": "synthetic_runner_metabolic_lab",
            "native_execution_attested": False,
            "production": False,
        }
        if not self._gate.acquire(blocking=False):
            return {**base, "status": "DEFERRED", "reason": "busy"}
        try:
            if self._closed:
                return {**base, "status": "DEFERRED", "reason": "closed"}
            if self._ledger is not None and self._ledger.failed:
                return {**base, "status": "DEFERRED", "reason": "rest_ledger_failed"}
            if self._adaptive is not None and self._adaptive.pending:
                now = self._clock()
                try:
                    reading = self._resources() if self._check() is None else {}
                except Exception:  # noqa: BLE001 - foreign host boundary
                    reading = {}
                if not self._adaptive.review(now, reading):
                    return {
                        **base,
                        "status": "DEFERRED",
                        "reason": "adaptive_rest",
                        "recovery": self._recovery_snapshot(now),
                    }
            elif self._clock() < self._rest_until:
                return {**base, "status": "DEFERRED", "reason": "rest"}
            reason = self._check()
            if reason is not None:
                return {**base, "status": "DEFERRED", "reason": reason}
            self._calls = 0
            self._reason = None
            self._discarded = False
            started = self._clock()
            successful = False
            if self._ledger is not None:
                self._ledger.begin()
            try:
                result = self._runner.run(
                    text,
                    source="synthetic_lab",
                    semantic_recall_enabled=False,
                    propose_neurons=False,
                )
                successful = result["status"] == "ok" and not self._discarded
            finally:
                if self._calls or self._ledger is not None:
                    # Provisional recovery interval, not calibrated on device.
                    self._rest_until = self._clock() + 15.0
                    if self._adaptive is not None:
                        now = self._clock()
                        try:
                            self._adaptive.complete(
                                now, now - started, discarded=not successful
                            )
                            self._rest_until = self._adaptive.deadline
                            if self._ledger is not None:
                                delay = min(120, max(15, ceil(self._rest_until - now)))
                                self._ledger.finish(delay)
                        except BaseException:
                            if self._ledger is not None:
                                self._ledger.failed = True
                            raise
            return {
                **base,
                "status": "DISCARDED" if self._discarded else "COMPLETED",
                "reason": self._reason,
                "model_calls": self._calls,
                "elapsed_ms": max(0, round((self._clock() - started) * 1000)),
                "rest_remaining_ms": max(
                    0, round((self._rest_until - self._clock()) * 1000)
                ),
                "run_id": result["run_id"],
                "run_status": result["status"],
                "run_path": result["run_path"],
                **(
                    {"recovery": self._recovery_snapshot(self._clock())}
                    if self._adaptive is not None
                    else {}
                ),
            }
        finally:
            self._gate.release()

    def close(self):
        with self._gate:
            if not self._closed:
                try:
                    self._runner.close()
                finally:
                    if self._ledger is not None:
                        self._ledger.close()
                    self._closed = True
