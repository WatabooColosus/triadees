"""Lab composition of fresh Android telemetry and the shared POSIX lease.

The trusted caller must measure the working set, provide fresh local telemetry,
and finish unloading synchronous model resources before leaving this context.
Exec workers must instead retain the inherited descriptor for their lifetime.
This module does not collect Android telemetry or execute a model.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from triade.learning.lab_android_admission import admit_android_native
from triade.learning.lab_model_slot import ModelSlotDenied, acquire_model_slot


@contextmanager
def acquire_admitted_model_slot(
    private_dir: Path,
    *,
    requested: bool,
    working_set_mib: int,
    read_telemetry: Callable[[], dict[str, Any]],
) -> Iterator[int]:
    """Require admission before acquisition and again under the shared lease."""
    if requested is not True:
        raise ModelSlotDenied("native_not_requested")

    def check() -> None:
        admission = admit_android_native(
            read_telemetry(),
            requested=True,
            working_set_mib=working_set_mib,
        )
        if not admission.allowed:
            raise ModelSlotDenied(admission.reason)

    check()
    with acquire_model_slot(private_dir) as fd:
        check()
        yield fd
