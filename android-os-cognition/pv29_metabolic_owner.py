"""Single experimental owner of a monotonic recovery window and durable intent."""

from math import ceil
from pathlib import Path
from threading import Lock

from mobile_governor import (
    BACKGROUND_ACTIVE_RAM_MIB,
    BACKGROUND_START_RAM_MIB,
    MANUAL_ACTIVE_RAM_MIB,
    MANUAL_START_RAM_MIB,
    inference_resources,
)
from pv29_adaptive_rest import AdaptiveRest
from pv29_rest_ledger import RestLedger


class MetabolicOwner:
    def __init__(self, path, now_ms):
        self._gate = Lock()
        self._ledger = RestLedger(path)
        self._rest = AdaptiveRest(
            max_gap_seconds=35.0, minimum_ram_mib=MANUAL_START_RAM_MIB
        )
        self._active = None
        self._active_interactive = False
        self._foreground_ready = False
        self._closed = False
        self._last_ms = -1
        try:
            self._ledger.restore(self._rest, self._time(now_ms))
        except BaseException:
            self._ledger.close()
            raise

    def _time(self, now_ms):
        if type(now_ms) is not int or now_ms < 0 or now_ms < self._last_ms:
            raise ValueError("invalid monotonic clock")
        self._last_ms = now_ms
        return now_ms / 1000

    @staticmethod
    def healthy(reading, *, active=False, interactive=True):
        if interactive is True:
            minimum = MANUAL_ACTIVE_RAM_MIB if active else MANUAL_START_RAM_MIB
        else:
            minimum = BACKGROUND_ACTIVE_RAM_MIB if active else BACKGROUND_START_RAM_MIB
        return inference_resources(reading, minimum_ram_mib=minimum) is None

    def reserve(
        self, now_ms, reading, *, permitted, foreground_pending, interactive=False
    ):
        with self._gate:
            now = self._time(now_ms)
            if self._closed or self._ledger.failed or self._active is not None:
                return False
            healthy = (
                permitted is True
                and foreground_pending is False
                and self.healthy(reading, interactive=interactive)
            )
            # Only a successful authenticated foreground turn in this process
            # can continue without waiting for background recovery. Every new
            # turn still needs fresh admission and the exclusive durable lease.
            if not healthy:
                self._foreground_ready = False
            continuation = interactive is True and self._foreground_ready and healthy
            if (
                self._rest.pending
                and not continuation
                and not self._rest.review(now, reading if healthy else {})
            ):
                return False
            if not healthy:
                return False
            self._ledger.begin()
            self._active = now
            self._active_interactive = interactive is True
            self._foreground_ready = False
            return True

    def finish(self, now_ms, *, successful):
        with self._gate:
            if self._closed or self._active is None:
                raise RuntimeError("no active metabolic cycle")
            try:
                now = self._time(now_ms)
                self._rest.complete(
                    now, now - self._active, discarded=successful is not True
                )
                delay = min(120, max(15, ceil(self._rest.deadline - now)))
                self._ledger.finish(delay)
                self._foreground_ready = self._active_interactive and successful is True
                self._active = None
                self._active_interactive = False
            except BaseException:
                self._ledger.failed = True
                raise

    def observe(self, now_ms, reading, *, permitted):
        with self._gate:
            now = self._time(now_ms)
            if (
                not self._closed
                and not self._ledger.failed
                and self._active is None
                and self._rest.pending
            ):
                if permitted is not True or not self.healthy(reading):
                    self._foreground_ready = False
                self._rest.review(now, reading if permitted is True else {})

    def maintenance_allowed(self):
        """No semantic model work during unresolved recovery or active Qwen."""
        with self._gate:
            return (
                not self._closed
                and not self._ledger.failed
                and self._active is None
                and not self._rest.pending
            )

    def snapshot(self, now_ms):
        with self._gate:
            now = self._time(now_ms)
            active = self._active is not None
            available = not self._closed and not self._ledger.failed
            pending = self._rest.pending
            known = available and pending and not active
            return {
                "scope": "experimental_metabolic_owner",
                "status": (
                    "UNAVAILABLE"
                    if not available
                    else "INFLIGHT"
                    if active
                    else "REST"
                    if pending
                    else "IDLE"
                ),
                "remaining_minimum_ms": (
                    max(0, ceil((self._rest.deadline - now) * 1000)) if known else None
                ),
                "remaining_rest_known": known,
                "healthy_samples": self._rest.samples,
                "foreground_continuation_candidate": (
                    available and not active and self._foreground_ready
                ),
                "sample_elapsed_ms": now_ms,
                "recovery_verified": False,
                "execution_authorized": False,
                "production": False,
            }

    def close(self):
        with self._gate:
            if not self._closed:
                self._ledger.close()
                self._closed = True


# Single app-process owner for the explicit native instrumentation route.
# The supervisor may inspect it, but cannot open it or grant a reservation.
class _Registry:
    def __init__(self):
        self.lock = Lock()
        self.owner = None
        self.path = None


_registry = _Registry()


def open_owner(path, now_ms):
    path = Path(path).absolute()
    with _registry.lock:
        if _registry.owner is None:
            _registry.owner = MetabolicOwner(path, now_ms)
            _registry.path = path
        elif _registry.path != path:
            raise RuntimeError("metabolic owner already bound")
        return _registry.owner


def inspect_owner(path, now_ms, reading=None):
    with _registry.lock:
        path = Path(path).absolute()
        if _registry.owner is None:
            if reading is None or RestLedger.inspect(path) is None:
                return None
            # An authorized supervisor may recover existing intent, never
            # create a new ledger or reserve a model on behalf of a worker.
            _registry.owner = MetabolicOwner(path, now_ms)
            _registry.path = path
        if _registry.path != path:
            return None
        if reading is not None:
            _registry.owner.observe(now_ms, reading, permitted=True)
        return _registry.owner.snapshot(now_ms)


def semantic_admission(path):
    """Advisory only; callers still require native authorization and locking."""
    path = Path(path).absolute()
    with _registry.lock:
        if _registry.owner is not None:
            return _registry.path == path and _registry.owner.maintenance_allowed()
        try:
            return RestLedger.inspect(path) is None
        except (OSError, ValueError):
            return False
