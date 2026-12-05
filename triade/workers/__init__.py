"""Triade Living Workers: ciclos de neuronas persistentes, seguros y auditables.

Load the public services only when requested, so importing a planning contract
does not initialize the desktop execution stack.
"""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .background_service import WorkerBackgroundService
    from .scheduler import WorkerScheduler
    from .state_store import WorkerStateStore
    from .worker_loop import WorkerLoop

__all__ = [
    "WorkerBackgroundService",
    "WorkerLoop",
    "WorkerScheduler",
    "WorkerStateStore",
]

_EXPORTS = {
    "WorkerBackgroundService": ".background_service",
    "WorkerLoop": ".worker_loop",
    "WorkerScheduler": ".scheduler",
    "WorkerStateStore": ".state_store",
}


def __getattr__(name: str):
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(_EXPORTS[name], __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
