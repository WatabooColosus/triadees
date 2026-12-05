"""Servicios internos de runtime local de Tríade."""

from typing import TYPE_CHECKING

from .event_bus import (
    build_context_from_events,
    list_recent_events,
    mark_event_processed,
    publish_event,
)

if TYPE_CHECKING:
    from .supervisor import InternalRuntimeSupervisor

__all__ = [
    "InternalRuntimeSupervisor",
    "build_context_from_events",
    "list_recent_events",
    "mark_event_processed",
    "publish_event",
]


def __getattr__(name: str):
    if name == "InternalRuntimeSupervisor":
        from .supervisor import InternalRuntimeSupervisor

        globals()[name] = InternalRuntimeSupervisor
        return InternalRuntimeSupervisor
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__))
