"""Public worker exports must not eagerly load the execution engine."""

import subprocess
import sys
from pathlib import Path


def test_read_only_worker_import_does_not_load_engine():
    root = Path(__file__).resolve().parents[1]
    code = """
import sys
import triade.workers as workers
assert 'triade.workers.worker_loop' not in sys.modules
assert 'triade.workers.background_service' not in sys.modules
from triade.workers import WorkerScheduler, WorkerStateStore
from triade.workers.scheduler import WorkerScheduler as CanonicalScheduler
from triade.workers.state_store import WorkerStateStore as CanonicalStore
assert WorkerScheduler is CanonicalScheduler
assert WorkerStateStore is CanonicalStore
assert 'triade.workers.worker_loop' not in sys.modules
assert 'triade.workers.background_service' not in sys.modules
from triade.services.supervisor import InternalRuntimeSupervisor
from triade.core.context_engine import build_living_context_for_chat
assert 'triade.workers.worker_loop' not in sys.modules
assert 'triade.workers.background_service' not in sys.modules
from triade.workers import WorkerBackgroundService
assert 'triade.workers.worker_loop' not in sys.modules
assert 'triade.runtime.effect_receipt' not in sys.modules
from triade.workers import WorkerLoop
from triade.workers.worker_loop import WorkerLoop as CanonicalLoop
from triade.workers.background_service import WorkerBackgroundService as CanonicalService
assert WorkerLoop is CanonicalLoop
assert WorkerBackgroundService is CanonicalService
"""
    subprocess.run([sys.executable, "-c", code], cwd=root, check=True, timeout=60)
