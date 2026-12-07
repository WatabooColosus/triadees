from unittest.mock import Mock, patch

import pytest

from triade.learning.lab_android_clock_bridge import (
    _bind_reading,
    admit_from_live_android_reading,
)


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
    with patch(\n        "triade.learning.lab_android_clock_bridge.time.CLOCK_BOOTTIME",\n        None,\n        create=True,\n    ):
        result = admit_from_live_android_reading(
            read, requested=True, working_set_mib=512
        )
    assert result.reason == "android_boot_clock_unavailable"
    read.assert_not_called()
