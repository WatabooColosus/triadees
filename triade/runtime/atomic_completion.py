"""Recoverable DB/filesystem completion protocol."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore


class AtomicCompletionCoordinator:
    def __init__(self, store: AutonomousTaskStore) -> None:
        self.store = store

    def complete(
        self,
        *,
        task_id: str,
        worker_id: str,
        lease_generation: int,
        artifacts: CanonicalTaskArtifacts,
        staging_path: Path,
        event_recorder: Callable[[], None] | None = None,
        publisher: Callable[[Path, Path], bool] | None = None,
    ) -> bool:
        task = self.store.get(task_id)
        if (
            task is None
            or task.get("worker_id") != worker_id
            or task.get("lease_generation") != lease_generation
        ):
            return False
        try:
            artifacts.verify_completion(staging_path, task, worker_id, lease_generation)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return False
        final_ref = str(artifacts.path / "result.json")
        if not self.store.prepare_completion(
            task_id, worker_id, lease_generation, final_ref
        ):
            return False
        try:
            if publisher is None:
                artifacts.publish(staging_path)
            elif publisher(staging_path, artifacts.path) is not True:
                # Do not fall back to an unguarded rename on authority denial.
                # Recovery resolves the prepared state without repeating effects.
                return False
            artifacts.verify_completion(
                artifacts.path, task, worker_id, lease_generation
            )
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return False
        if event_recorder is not None:
            try:
                event_recorder()
            except (OSError, ImportError, RuntimeError, ValueError):
                return False
        return self.store.finalize_completion(
            task_id, worker_id, lease_generation, final_ref
        )
