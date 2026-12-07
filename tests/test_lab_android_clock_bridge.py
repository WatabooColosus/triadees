import time
from unittest.mock import Mock, patch

import pytest

from triade.learning.lab_android_clock_bridge import (
    _bind_reading,
    admit_from_live_android_reading,
)
from triade.learning.lab_native_admission import NativeAdmission


def reading():
    return {
        "clock": "android_elapsed_realtime_nanos",
        "scope": "android_app_process",
        "sampleMonotonic": None,
        "sampleStartedElapsedNanos": 2_000_000_000,
        "sampleFinishedElapsedNanos": 3_000_000_000,
        "collectionDurationNanos": 1_000_000_000,
        "load1min": None,
    }


def bind(data, before=1_000_000_000, after=4_000_000_000):
    return _bind_reading(
        data, boot_before=before, boot_after=after, monotonic_after=20.0
    )


def test_conservative_age_and_unknown_preserved():
    original = reading()
    bound = bind(original)
    assert bound is not None
    assert bound["sampleMonotonic"] == 17.0
    assert bound["load1min"] is None
    assert original["sampleMonotonic"] is None


@pytest.mark.parametrize(
    "changes",
    [
        {"clock": "wrong"},
        {"scope": "remote"},
        {"sampleMonotonic": 20.0},
        {"sampleStartedElapsedNanos": 0},
        {"sampleFinishedElapsedNanos": 5_000_000_000},
        {"collectionDurationNanos": 0},
        {"sampleStartedElapsedNanos": True},
    ],
)
def test_invalid_provenance_denied(changes):
    assert bind({**reading(), **changes}) is None


def test_stale_bridge_denied():
    assert bind(reading(), after=7_000_000_000) is None


def test_symbolic_does_not_collect():
    read = Mock()
    assert not admit_from_live_android_reading(
        read, requested=False, working_set_mib=512
    ).allowed
    read.assert_not_called()


def test_unavailable_boot_clock_does_not_collect():
    read = Mock()
    with patch(
        "triade.learning.lab_android_clock_bridge.time.CLOCK_BOOTTIME",
        None,
        create=True,
    ):
        result = admit_from_live_android_reading(
            read, requested=True, working_set_mib=512
        )
    assert result.reason == "android_boot_clock_unavailable"
    read.assert_not_called()


@pytest.mark.parametrize(
    ("final_boot", "allowed"),
    [
        (4_500_000_000, True),
        (6_000_000_001, False),
        (3_999_999_999, False),
    ],
)
def test_recheck_after_governor_decision(final_boot, allowed):
    # A suspend can advance BOOTTIME while the Python monotonic clock stalls.
    module = "triade.learning.lab_android_clock_bridge"
    read = Mock(return_value=reading())
    with (
        patch(f"{module}.time.CLOCK_BOOTTIME", 7, create=True),
        patch(
            f"{module}.time.clock_gettime_ns",
            side_effect=[1_000_000_000, 4_000_000_000, final_boot],
            create=True,
        ) as clock,
        patch(f"{module}.time.monotonic", return_value=20.0),
        patch(
            f"{module}.admit_android_native",
            return_value=NativeAdmission(True, "optional_native_allowed"),
        ) as governor,
    ):
        result = admit_from_live_android_reading(
            read, requested=True, working_set_mib=512
        )
    assert result.allowed is allowed
    if not allowed:
        assert result.reason == "android_reading_clock_unverified"
    assert clock.call_count == 3
    read.assert_called_once_with()
    governor.assert_called_once()
    assert governor.call_args.args[0]["sampleMonotonic"] == 17.0


@pytest.mark.skipif(
    not hasattr(time, "CLOCK_BOOTTIME"), reason="requires Linux boottime"
)
@pytest.mark.parametrize(
    ("overrides", "working_set", "expected"),
    [
        ({}, 1024, "optional_native_allowed"),
        ({"batteryPercent": 20}, 1024, "battery_low"),
        ({"diskGiB": 1}, 1024, "disk_low"),
        ({"load1min": None}, 1024, "telemetry_incomplete"),
        ({"load1min": 17}, 1024, "cpu_pressure"),
        ({"ramMiB": 1500}, 1024, "ram_reserve"),
        ({"thermal": 3}, 1024, "android_thermal_not_normal"),
        ({"powerSave": True}, 1024, "android_power_save_or_unknown"),
        ({}, 0, "working_set_unknown"),
    ],
)
def test_live_clock_through_real_canonical_policy(overrides, working_set, expected):
    # Real host clock and real governor; resource values are controlled fixtures.
    def collect():
        start = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        sample = {
            **reading(),
            "ramMiB": 3072,
            "diskGiB": 10,
            "cpuCount": 8,
            "load1min": 1.0,
            "batteryPercent": 80,
            "charging": False,
            "thermal": 0,
            "lowMemory": False,
            "powerSave": False,
            **overrides,
        }
        end = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        return {
            **sample,
            "sampleStartedElapsedNanos": start,
            "sampleFinishedElapsedNanos": end,
            "collectionDurationNanos": end - start,
        }

    result = admit_from_live_android_reading(
        collect, requested=True, working_set_mib=working_set
    )
    assert result.reason == expected
    assert result.allowed is (expected == "optional_native_allowed")
