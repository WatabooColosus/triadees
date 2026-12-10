"""Experimental recovery gate for one Runner lifecycle, not a native permit."""

from math import isfinite

from mobile_governor import inference_resources


class AdaptiveRest:
    """Preserve the 15-second floor and the configured recovery RAM budget."""

    def __init__(self, max_gap_seconds=5.0, *, minimum_ram_mib=3072):
        if type(max_gap_seconds) not in (int, float) or not 5 <= max_gap_seconds <= 35:
            raise ValueError("invalid recovery sample cadence")
        if minimum_ram_mib not in (1024, 2048, 3072):
            raise ValueError("invalid recovery memory budget")
        self.minimum_ram_mib = minimum_ram_mib
        self.max_gap_seconds = max_gap_seconds
        self.deadline = 0.0
        self.last = None
        self.healthy_since = None
        self.samples = 0
        self.pending = False

    def complete(self, now, duration, *, discarded):
        if not all(
            type(v) in (int, float) and isfinite(v) and v >= 0 for v in (now, duration)
        ):
            raise ValueError("invalid recovery clock")
        # Conservative provisional rule; not a fit to physical measurements.
        delay = max(15.0, min(120.0, duration))
        if discarded:
            delay = max(60.0, delay)
        self.deadline = max(self.deadline, now + delay)
        self.pending = True
        self.last = now
        self.healthy_since = None
        self.samples = 0

    def review(self, now, reading):
        if not self.pending:
            return True
        if type(now) not in (int, float) or not isfinite(now) or now < self.last:
            self.healthy_since = None
            self.samples = 0
            return False
        if now == self.last:
            return False
        gap = now - self.last
        self.last = now
        healthy = (
            inference_resources(reading, minimum_ram_mib=self.minimum_ram_mib) is None
        )
        if not healthy:
            self.deadline = max(self.deadline, now + 15.0)
            self.healthy_since = None
            self.samples = 0
            return False
        if gap > self.max_gap_seconds or self.healthy_since is None:
            self.healthy_since = now
            self.samples = 1
        else:
            self.samples += 1
        if (
            now >= self.deadline
            and self.samples >= 4
            and now - self.healthy_since >= 15.0
        ):
            self.pending = False
            return True
        return False

    def snapshot(self, now):
        return {
            "pending": self.pending,
            "remaining_minimum_ms": max(0, round((self.deadline - now) * 1000)),
            "healthy_samples": self.samples,
            "physical_calibration_verified": False,
            "execution_authorized": False,
            "durable_across_restart": False,
        }
