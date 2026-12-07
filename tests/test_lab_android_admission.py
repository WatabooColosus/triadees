"""Contract tests for the Android native admission adapter (no device claim)."""

import time

import pytest

from triade.learning.lab_android_admission import admit_android_native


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


def test_normal_sample_admitted():
    result = admit_android_native(reading(), requested=True, working_set_mib=1024)
    assert result.allowed


@pytest.mark.parametrize(
    "patch",
    [
        {"lowMemory": True},
        {"lowMemory": None},
        {"powerSave": True},
        {"powerSave": None},
        {"thermal": 1},
        {"thermal": 4},
        {"thermal": False},
        {"ramMiB": 1500},
        {"ramMiB": float("nan")},
        {"diskGiB": 1},
        {"batteryPercent": 20},
        {"charging": None},
        {"load1min": None},
        {"load1min": 17},
        {"cpuCount": 0},
        {"sampleMonotonic": None},
    ],
)
def test_unsafe_or_unobserved_sample_denied(patch):
    result = admit_android_native(
        {**reading(), **patch}, requested=True, working_set_mib=1024
    )
    assert not result.allowed


def test_stale_future_and_unrequested_samples_denied():
    for offset in (-6, 6):
        sample = {**reading(), "sampleMonotonic": time.monotonic() + offset}
        result = admit_android_native(sample, requested=True, working_set_mib=1024)
        assert not result.allowed
    result = admit_android_native(reading(), requested=False, working_set_mib=1024)
    assert not result.allowed


def test_unmeasured_working_set_denied():
    result = admit_android_native(reading(), requested=True, working_set_mib=0)
    assert not result.allowed
