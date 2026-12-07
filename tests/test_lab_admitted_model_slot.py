"""Exercise admission and the real shared slot on a Linux host."""

import sys
import time

import pytest

from triade.learning.lab_admitted_model_slot import acquire_admitted_model_slot
from triade.learning.lab_model_slot import ModelSlotDenied, acquire_model_slot

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="Linux host slot protocol"
)


def reading():
    return {
        "ramMiB": 3072,
        "diskGiB": 10,
        "cpuCount": 8,
        "load1min": 1.0,
        "batteryPercent": 80,
        "charging": False,
        "thermal": 0,
        "lowMemory": False,
        "powerSave": False,
        "sampleMonotonic": time.monotonic(),
    }


def lease(path, reader=reading, requested=True):
    return acquire_admitted_model_slot(
        path,
        requested=requested,
        working_set_mib=1024,
        read_telemetry=reader,
    )


def test_unrequested_work_does_not_read_or_create_slot(tmp_path):
    def unexpected():
        pytest.fail("unrequested work must not read telemetry")

    with (
        pytest.raises(ModelSlotDenied, match="native_not_requested"),
        lease(tmp_path, unexpected, requested=False),
    ):
        pytest.fail("unrequested model admitted")
    assert not (tmp_path / "native.slot").exists()


def test_unsafe_preflight_creates_no_slot(tmp_path):
    def hot():
        return {**reading(), "thermal": 4}

    with (
        pytest.raises(ModelSlotDenied, match="android_thermal_not_normal"),
        lease(tmp_path, hot),
    ):
        pytest.fail("unsafe model admitted")
    assert not (tmp_path / "native.slot").exists()


def test_recheck_denies_new_pressure_and_releases(tmp_path):
    tmp_path.chmod(0o700)
    samples = iter([reading(), {**reading(), "lowMemory": True}])
    with (
        pytest.raises(ModelSlotDenied, match="android_memory_pressure_or_unknown"),
        lease(tmp_path, lambda: next(samples)),
    ):
        pytest.fail("model admitted after pressure change")
    with acquire_model_slot(tmp_path):
        pass


def test_admitted_lease_denies_competing_work(tmp_path):
    tmp_path.chmod(0o700)
    with (
        lease(tmp_path),
        pytest.raises(ModelSlotDenied, match="model_slot_busy"),
        lease(tmp_path),
    ):
        pytest.fail("second model admitted")
    with lease(tmp_path):
        pass
