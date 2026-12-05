"""Build an explicit mobile Python subset. Never edit the repository originals."""

import hashlib
import json
import shutil
import sys
from pathlib import Path

FILES = (
    "triade/__init__.py",
    "triade/core/__init__.py",
    "triade/core/contracts.py",
    "triade/core/central.py",
    "triade/core/hypothalamus.py",
    "triade/core/crystal.py",
    "triade/core/safety.py",
    "triade/core/verification.py",
    "triade/core/triadic_cycle.py",
    "triade/core/plan_rollback.py",
    "triade/db/__init__.py",
    "triade/db/sqlite3.py",
    "triade/hypothalamus/__init__.py",
    "triade/hypothalamus/cognitive_load.py",
    "triade/hypothalamus/senses.py",
    "triade/hypothalamus/vice_virtue.py",
    "triade/memory/__init__.py",
    "triade/memory/hypothalamus_store.py",
    "triade/memory/relational_modulation.py",
    "triade/memory/migrations/022_relational_modulation.sql",
    "triade/memory/schemas.sql",
    "triade/runtime/task_status.py",
    "triade/runtime/task_leases.py",
    "triade/runtime/event_scheduler.py",
    "triade/runtime/wake_bus.py",
    "triade/memory/migrations/009_runtime_resilience.sql",
    "triade/memory/migrations/012_truthful_task_states.sql",
    "triade/memory/migrations/013_lease_fencing.sql",
    "triade/models/__init__.py",
    "triade/models/model_provider.py",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("mobile source contract changed: " + old[:80])
    return text.replace(old, new, 1)


def package(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    if source == target or target in source.parents:
        raise ValueError("separate package destination required")
    manifest = {}
    for relative in FILES:
        src, dst = source / relative, target / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        manifest[relative] = {"source_sha256": sha(src), "packaged_sha256": sha(dst)}
    # task_status is pure Python; the desktop runtime package imports unrelated
    # task services eagerly. Those services are intentionally not included.
    (target / "triade/runtime/__init__.py").write_text(
        '"""Mobile subset: task queue and event scheduler; full workers unavailable."""\n',
        encoding="utf-8",
    )
    # Keep the canonical connection lifecycle unchanged. Native Android telemetry
    # is provided by Java; unsupported desktop metrics must raise, not fake values.
    p = target / "triade/db/sqlite3.py"
    text = p.read_text()
    text = replace_once(
        text,
        "import psutil\n",
        "try:\n    import psutil\nexcept ImportError:\n    psutil = None\n",
    )
    text = replace_once(
        text,
        "    database_path = str(Path(database).resolve())",
        '    if psutil is None:\n        raise RuntimeError("desktop resource metrics unavailable on mobile")\n    database_path = str(Path(database).resolve())',
    )
    p.write_text(text, encoding="utf-8")
    manifest["triade/db/sqlite3.py"]["packaged_sha256"] = sha(p)
    manifest["triade/runtime/__init__.py"] = {
        "source_sha256": sha(source / "triade/runtime/__init__.py"),
        "packaged_sha256": sha(target / "triade/runtime/__init__.py"),
        "profile": "task_queue_and_event_scheduler",
    }
    for relative, destination in (
        (
            "android-os-bridge/android_native_provider.py",
            "triade/models/android_native_provider.py",
        ),
        ("android-os-cognition/mobile_cycle.py", "mobile_cycle.py"),
        ("android-os-cognition/cycle_probe.py", "cycle_probe.py"),
        ("android-os-cognition/scheduler_probe.py", "scheduler_probe.py"),
    ):
        dst = target / destination
        shutil.copy2(source / relative, dst)
        manifest[destination] = {
            "source_sha256": sha(source / relative),
            "packaged_sha256": sha(dst),
        }
    (target / "mobile_sources.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    package(sys.argv[1], sys.argv[2])
