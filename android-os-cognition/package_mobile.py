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
    "triade/core/run_artifacts.py",
    "triade/core/run_memory_trace.py",
    "triade/core/context_scope.py",
    "triade/core/runner_preflight.py",
    "triade/core/output_gate.py",
    "triade/core/response_coherence_gate.py",
    "triade/core/response_governance.py",
    "triade/core/neuron_candidate_gate.py",
    "triade/core/model_quality.py",
    "triade/core/runtime_scope.py",
    "triade/core/bodega.py",
    "triade/core/bodega_storage.py",
    "triade/core/planning_graph.py",
    "triade/consciousness/__init__.py",
    "triade/consciousness/focus.py",
    "triade/consciousness/salience.py",
    "triade/consciousness/working_memory.py",
    "triade/constitution/enforcer.py",
    "triade/constitution/autonomy.py",
    "triade/constitution/safety_composition.py",
    "triade/constitution/mobile_authority.py",
    "triade/memory/semantic_governance.py",
    "triade/memory/semantic_embedding_engine.py",
    "triade/memory/semantic_search.py",
    "triade/memory/mobile_semantic.py",
    "triade/models/ollama_client.py",
    "triade/runtime/inference_authority.py",
    "triade/memory/migrations/001_9A_semantic_memory.sql",
    "triade/core/config.py",
    "triade/core/resource_governor.py",
    "triade/core/life_pulse.py",
    "triade/core/self_reflection.py",
    "triade/core/conversation_analyzer.py",
    "triade/core/neuron_creator.py",
    "triade/core/neuron_trainer.py",
    "triade/core/neuron_registry.py",
    "triade/core/background_neurons.py",
    "triade/core/experimental_neuron_runtime.py",
    "triade/core/neuron_activity_store.py",
    "triade/core/neuron_formation_pipeline.py",
    "triade/core/mobile_neuron_planning.py",
    "triade/core/neuron_mission_selector.py",
    "triade/core/neuron_missions.py",
    "triade/core/run_system_events.py",
    "triade/core/error_bus.py",
    "triade/memory/auto_identity_store.py",
    "triade/memory/trust_store.py",
    "triade/memory/migrations/006_hypothalamus_pv14.sql",
    "triade/observability/__init__.py",
    "triade/observability/cycle_trace.py",
    "triade/qualia/__init__.py",
    "triade/qualia/contracts.py",
    "triade/qualia/bus.py",
    "triade/qualia/adapters.py",
    "triade/qualia/reports.py",
    "triade/qualia/router.py",
    "triade/qualia/state.py",
    "triade/qualia/store.py",
    "triade/qualia/introspection.py",
    "triade/qualia/meaning.py",
    "triade/qualia/fragmentation.py",
    "triade/qualia/continuity.py",
    "triade/qualia/qualia_packet.py",
    "triade/core/architecture_contract.py",
    "triade/core/guarded_web.py",
    "triade/neurons/__init__.py",
    "triade/neurons/curriculum.py",
    "triade/neurons/functional_evidence.py",
    "triade/memory/migrations/004_qualia_bus.sql",
    "triade/metabolism/__init__.py",
    "triade/metabolism/contracts.py",
    "triade/metabolism/coordinator.py",
    "triade/metabolism/budget.py",
    "triade/metabolism/health.py",
    "triade/metabolism/needs.py",
    "triade/metabolism/policy.py",
    "triade/metabolism/receipts.py",
    "triade/metabolism/recovery.py",
    "triade/metabolism/scheduler.py",
    "triade/metabolism/signals.py",
    "triade/memory/migrations/032_metabolic_core.sql",
    "triade/runtime/live_heartbeat.py",
    "triade/core/central.py",
    "triade/core/cognitive_route.py",
    "triade/core/symbolic_arithmetic.py",
    "triade/core/symbolic_logic.py",
    "triade/hypothalamus/directed_curiosity.py",
    "triade/qualia/research_needs.py",
    "triade/qualia/evidence_temporal.py",
    "triade/memory/semantic_store.py",
    "triade/runtime/rest_observation.py",
    "triade/runtime/process_lock.py",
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
    "triade/runtime/atomic_completion.py",
    "triade/runtime/task_artifacts.py",
    "triade/runtime/effect_rules.py",
    "triade/runtime/event_scheduler.py",
    "triade/runtime/wake_bus.py",
    "triade/memory/migrations/009_runtime_resilience.sql",
    "triade/memory/migrations/012_truthful_task_states.sql",
    "triade/memory/migrations/013_lease_fencing.sql",
    "triade/models/__init__.py",
    "triade/models/model_provider.py",
    "triade/models/model_router.py",
    "triade/models/hardware_profile.py",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("mobile source contract changed: " + old[:80])
    return text.replace(old, new, 1)


def package(source, target, *, runner_probe=False):
    source, target = Path(source).resolve(), Path(target).resolve()
    if source == target or target in source.parents:
        raise ValueError("separate package destination required")
    manifest = {}
    probe_files = (
        "triade/core/runner.py",
        "triade/workers/__init__.py",
        "triade/workers/concurrency.py",
        "triade/core/runner_isolated_cycle.py",
        "triade/core/runner_isolated_inference.py",
        "triade/runtime/cancellation.py",
        "triade/core/runner_isolated_recovery.py",
        "triade/core/run_neuron_orchestrator.py",
        "triade/core/run_result.py",
        "triade/models/model_client_factory.py",
        "triade/models/llamacpp_client.py",
    )
    # The Android bootstrap may reuse a directory with unrelated assets.
    # Never delete them; refuse a default build contaminated by probe files.
    if not runner_probe and any(
        (target / relative).exists() or (target / relative).is_symlink()
        for relative in probe_files
    ):
        raise ValueError("experimental Runner files in default mobile destination")
    if not runner_probe and (target / "triade/workers/worker_loop.py").exists():
        raise ValueError("full WorkerLoop in default mobile destination")
    for relative in (*FILES, *(probe_files if runner_probe else ())):
        src, dst = source / relative, target / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        manifest[relative] = {"source_sha256": sha(src), "packaged_sha256": sha(dst)}
    # task_status is pure Python; the desktop runtime package imports unrelated
    # task services eagerly. Those services are intentionally not included.
    (target / "triade/runtime/__init__.py").write_text(
        '"""Mobile subset: metabolism and task queue; full workers unavailable."""\n',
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
        "profile": "metabolism_queue_scheduler",
    }
    if runner_probe:
        # Avoid eager desktop service imports in this opt-in package.
        relative = "triade/workers/__init__.py"
        p = target / relative
        p.write_text(
            '"""Mobile probe: original concurrency registry, no WorkerLoop."""\n',
            encoding="utf-8",
        )
        manifest[relative]["packaged_sha256"] = sha(p)
    # The curriculum is available, not the desktop education worker.
    p = target / "triade/neurons/__init__.py"
    p.write_text(
        '"""Mobile curriculum only; education worker not packaged."""\n',
        encoding="utf-8",
    )
    manifest["triade/neurons/__init__.py"]["packaged_sha256"] = sha(p)
    # Import the original pure Qualia components without the desktop learning bus.
    p = target / "triade/qualia/__init__.py"
    p.write_text(
        '"""Mobile Qualia components; learning pipeline not packaged."""\n',
        encoding="utf-8",
    )
    manifest["triade/qualia/__init__.py"]["packaged_sha256"] = sha(p)
    # Defer the desktop Runner dependency; no stub claims to run it.
    p = target / "triade/core/life_pulse.py"
    text = replace_once(
        p.read_text(),
        "from .runner import TriadeRunner\n",
        "",
    )
    text = replace_once(
        text,
        "                        runner = TriadeRunner(",
        "                        from .runner import TriadeRunner\n\n"
        "                        runner = TriadeRunner(",
    )
    text = replace_once(
        text,
        "        doctor = TriadeRunner(",
        "        from .runner import TriadeRunner\n\n        doctor = TriadeRunner(",
    )
    p.write_text(text, encoding="utf-8")
    manifest["triade/core/life_pulse.py"]["packaged_sha256"] = sha(p)
    # The Linux/Android process identity path uses procfs, not psutil.
    # Keep the Windows-only dependency lazy in this packaged copy.
    p = target / "triade/runtime/process_lock.py"
    text = replace_once(p.read_text(), "\nimport psutil\n", "\n")
    text = text.replace(
        '        if os.name == "nt":\n            try:\n',
        '        if os.name == "nt":\n            try:\n                import psutil\n',
        2,
    )
    p.write_text(text, encoding="utf-8")
    manifest["triade/runtime/process_lock.py"]["packaged_sha256"] = sha(p)
    # The original heartbeat writer consumes an actual Android RAM reading.
    p = target / "triade/runtime/live_heartbeat.py"
    text = replace_once(
        p.read_text(), "import psutil  # type: ignore[import-untyped]\n", ""
    )
    text = replace_once(
        text,
        "def pulse(self) -> dict[str, Any]:",
        "def pulse(self, ram_available_mb) -> dict[str, Any]:",
    )
    text = replace_once(text, "        memory = psutil.virtual_memory()\n", "")
    text = text.replace("memory.available / 1024 / 1024", "ram_available_mb")
    p.write_text(text, encoding="utf-8")
    manifest["triade/runtime/live_heartbeat.py"]["packaged_sha256"] = sha(p)
    for relative, destination in (
        (
            "android-os-bridge/android_native_provider.py",
            "triade/models/android_native_provider.py",
        ),
        ("android-os-cognition/mobile_cycle.py", "mobile_cycle.py"),
        (
            "android-os-cognition/pv18_formation_observation.py",
            "pv18_formation_observation.py",
        ),
        (
            "android-os-cognition/pv18_qualia_observation.py",
            "pv18_qualia_observation.py",
        ),
        (
            "android-os-cognition/pv16_language_candidate.py",
            "pv16_language_candidate.py",
        ),
        (
            "android-os-cognition/pv16_ontology_candidate.py",
            "pv16_ontology_candidate.py",
        ),
        ("android-os-cognition/pv16_qualia_candidate.py", "pv16_qualia_candidate.py"),
        (
            "android-os-cognition/teaching_receipt_candidate.py",
            "teaching_receipt_candidate.py",
        ),
        ("android-os-cognition/cycle_probe.py", "cycle_probe.py"),
        ("android-os-cognition/pv21_knowledge_probe.py", "pv21_knowledge_probe.py"),
        ("android-os-cognition/pv21_native_lab.py", "pv21_native_lab.py"),
        (
            "android-os-cognition/pv21_symbolic_assistance.py",
            "pv21_symbolic_assistance.py",
        ),
        ("android-os-cognition/pv22_symbolic_route.py", "pv22_symbolic_route.py"),
        ("android-os-cognition/pv22_device_lab.py", "pv22_device_lab.py"),
        ("android-os-cognition/pv21_education_ab.py", "pv21_education_ab.py"),
        ("android-os-cognition/mobile_router.py", "mobile_router.py"),
        ("android-os-cognition/metabolic_probe.py", "metabolic_probe.py"),
        ("android-os-cognition/metabolic_continuity.py", "metabolic_continuity.py"),
        ("android-os-cognition/metabolic_queue_probe.py", "metabolic_queue_probe.py"),
        ("android-os-cognition/resident_mission.py", "resident_mission.py"),
        ("android-os-cognition/mobile_governor.py", "mobile_governor.py"),
        (
            "android-os-cognition/canonical_formation_bodega.py",
            "canonical_formation_bodega.py",
        ),
        (
            "android-os-cognition/canonical_resident_formation.py",
            "canonical_resident_formation.py",
        ),
        (
            "android-os-cognition/canonical_mission_evidence.py",
            "canonical_mission_evidence.py",
        ),
        (
            "android-os-cognition/canonical_resident_maintenance.py",
            "canonical_resident_maintenance.py",
        ),
        (
            "android-os-cognition/pv26_maintenance_dispatch.py",
            "pv26_maintenance_dispatch.py",
        ),
        (
            "android-os-cognition/pv26_resident_maintenance.py",
            "pv26_resident_maintenance.py",
        ),
        (
            "android-os-cognition/pv26_central_maintenance.py",
            "pv26_central_maintenance.py",
        ),
        ("android-os-cognition/pv17_rest_policy.py", "pv17_rest_policy.py"),
        ("android-os-cognition/pv18_resident_gate.py", "pv18_resident_gate.py"),
        ("android-os-cognition/qualia_probe.py", "qualia_probe.py"),
        ("android-os-cognition/resident_qualia.py", "resident_qualia.py"),
        ("android-os-cognition/resident_life.py", "resident_life.py"),
        ("android-os-cognition/life_observation_probe.py", "life_observation_probe.py"),
        ("android-os-cognition/neuron_formation_probe.py", "neuron_formation_probe.py"),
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
    package(sys.argv[1], sys.argv[2], runner_probe="--runner-probe" in sys.argv[3:])
