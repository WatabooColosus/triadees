"""Triade Living Workers: ciclos de neuronas persistentes, seguros y auditables.

Importing a planner or a read-only store must not load the background execution
engine. Public exports remain available on demand; no dependency is emulated.
"""

from importlib import import_module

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


def __getattr__(name):
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(name)
    value = getattr(import_module(module, __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
