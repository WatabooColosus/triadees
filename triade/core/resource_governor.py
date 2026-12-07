"""Resource Governor · decide modo de trabajo según recursos, energía y Ollama Blood."""

from __future__ import annotations

import os
from typing import Any

WORK_MODES = [
    "blocked",
    "cooldown",
    "observe_only",
    "light_background",
    "balanced_background",
    "full_local",
    "full_local_guarded",
]
WORK_MODE_RANK = {m: i for i, m in enumerate(WORK_MODES)}

# Piso de RAM por debajo del cual el sistema se detiene. El comentario de
# diseño original dice que con 1 GB libre "el modelo puede ocupar el resto de
# la RAM mientras usa la GPU y provocar presión extrema"; ese piso se mantiene.
RAM_CRITICAL_GB = 1.0
# Sobre el piso y por debajo de `slow_full_eligible` el sistema no se detiene:
# degrada a `light_background`. Ver `decide_work_mode`.
RAM_DEGRADED_GB = 1.5


def decide_work_mode(
    resource_probe: dict[str, Any],
    ollama_blood: dict[str, Any],
    requested_mode: str | None = None,
) -> dict[str, Any]:
    """Evalúa recursos y decide el modo de trabajo máximo permitido.

    Returns dict con allowed_mode, effective_mode, reason y capacidades.
    """
    limits = resource_probe.get("limits", {})
    ram_gb = limits.get("ram_available_gb", 0.0)
    disk_gb = limits.get("disk_free_gb", 0.0)
    tier = limits.get("tier", "unknown")
    cpu_count = limits.get("cpu_count", 1)

    power = resource_probe.get("power", {})
    battery_pct = power.get("battery_percent")
    ac = power.get("ac_connected")
    load_1min = resource_probe.get("cpu", {}).get("load_1min")
    thermal_status = resource_probe.get("thermal", {}).get("thermal_status")
    can_reason = bool(ollama_blood.get("can_reason"))
    can_embed = bool(ollama_blood.get("can_embed"))
    blood_ok = ollama_blood.get("status") in ("ok", "degraded_missing_models")
    vram_gb = float(resource_probe.get("gpu", {}).get("total_vram_gb") or 0.0)
    slow_full_requested = os.getenv("TRIADE_SLOW_FULL_LOCAL", "0").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    # Conserva margen real para Windows, la API y el navegador. Con 1 GB libre
    # el modelo puede ocupar el resto de la RAM mientras usa la GPU y provocar
    # presión extrema; full local entra solo desde 1.5 GB disponibles.
    slow_full_eligible = (
        slow_full_requested
        and ram_gb >= RAM_DEGRADED_GB
        and vram_gb >= 2.0
        and can_reason
    )
    resource_probe.get("warnings", [])

    reasons: list[str] = []
    downgrades: list[str] = []
    # Techo impuesto por la RAM. Las ramas siguientes de este governor eligen
    # el modo que quieren; este techo impide que lo eleven por encima de lo
    # que la RAM permite. Sin el, `tier == "high"` reconcedía `full_local`
    # por debajo del margen de diseño.
    ram_ceiling: str | None = None

    # --- Bloqueo por disco ---
    if disk_gb < 2:
        allowed_mode = "blocked"
        reasons.append(
            f"Disco libre insuficiente ({disk_gb} GB). Operaciones bloqueadas."
        )
        return _build_decision(
            allowed_mode,
            requested_mode,
            reasons,
            downgrades,
            resource_probe,
            ollama_blood,
        )

    # --- Full local serializado para el objetivo 8 GB + 2 GB VRAM ---
    # Solo se habilita explícitamente y conserva 1 GB para el sistema.
    if slow_full_eligible:
        allowed_mode = "full_local_guarded"
        reasons.append(
            f"Perfil slow full local: {ram_gb} GB RAM libre y {vram_gb} GB VRAM; ejecución serializada."
        )
    # --- Detención por RAM crítica ---
    elif ram_gb <= RAM_CRITICAL_GB:
        allowed_mode = "cooldown"
        reasons.append(f"RAM disponible muy baja ({ram_gb} GB). Cooldown forzado.")
        return _build_decision(
            allowed_mode,
            requested_mode,
            reasons,
            downgrades,
            resource_probe,
            ollama_blood,
        )
    # --- Degradación graduada por RAM ---
    # Antes esta banda no existía: por debajo de 1.5 GB el sistema caía
    # directo a `cooldown`, que bloquea `run_workers`, `neuron_nutrition`,
    # `learning_evaluation` y `stable_consolidation`, y el supervisor
    # descartaba el ciclo entero (`supervisor.py`: `effective_mode in
    # ("cooldown", "blocked")`). Medido el 2026-10-04, esta máquina se
    # movía entre 1.29 y 1.38 GB: 38 de 123 ciclos descartados (30.9%) sin
    # evidencia de aprendizaje nueva, porque la banda que bloqueaba el
    # trabajo pesado era justamente la que más se visitaba.
    #
    # El margen de diseño se conserva entero: por debajo de 1.5 GB nunca hay
    # full local, ni consolidación, ni escritura en el repo, ni tests, ni
    # build. Lo que se recupera es poder trabajar y medir.
    elif ram_gb < RAM_DEGRADED_GB:
        ram_ceiling = "light_background"
        reasons.append(
            f"RAM disponible limitada ({ram_gb} GB): máximo light_background; "
            f"full local exige {RAM_DEGRADED_GB} GB."
        )

    # --- Cooldown por batería crítica ---
    if battery_pct is not None and battery_pct < 15 and ac is not True:
        allowed_mode = "cooldown"
        reasons.append(f"Batería crítica ({battery_pct}%) sin AC.")
        return _build_decision(
            allowed_mode,
            requested_mode,
            reasons,
            downgrades,
            resource_probe,
            ollama_blood,
        )

    # --- Observe-only por batería baja ---
    if battery_pct is not None and battery_pct < 25 and ac is not True:
        allowed_mode = "observe_only"
        reasons.append(f"Batería baja ({battery_pct}%) sin AC.")
    # La seguridad térmica tiene prioridad sobre la carga de CPU y sobre
    # TRIADE_SLOW_FULL_LOCAL: FULL lento nunca debe anular una alarma térmica.
    elif thermal_status == "critical":
        allowed_mode = "cooldown"
        reasons.append("Temperatura crítica.")
    elif thermal_status == "high":
        allowed_mode = "observe_only"
        reasons.append("Temperatura elevada.")
    # Una carga de arranque alta no debe apagar el aprendizaje y los workers
    # cuando el propietario ha habilitado explícitamente FULL serializado.
    # La carga extrema sí limita el trabajo a light_background (no bloqueo).
    # El intervalo y la concurrencia real se limitan desde el arranque Colab.
    elif load_1min is not None and load_1min > cpu_count * 2:
        if slow_full_eligible and load_1min <= cpu_count * 4:
            allowed_mode = "full_local_guarded"
            reasons.append(
                f"FULL lento bajo presión CPU ({load_1min}/{cpu_count}); "
                "ejecución serializada por el operador, sin desactivar protecciones."
            )
        elif slow_full_eligible:
            allowed_mode = "light_background"
            reasons.append(
                f"CPU extremadamente saturada ({load_1min}/{cpu_count}); "
                "workers esenciales activos con carga reducida."
            )
        else:
            allowed_mode = "cooldown"
            reasons.append(
                f"Load average ({load_1min}) muy alto para {cpu_count} CPUs."
            )
    # --- Observación por falta de Ollama razonador ---
    elif not can_reason:
        allowed_mode = "light_background"
        reasons.append("Sin modelo razonador Ollama. Máximo light_background.")
        if not can_embed:
            downgrades.append("semantic_embedding")
        downgrades.append("learning_evaluation")
    # --- Observación por hardware low ---
    elif tier == "low" and not slow_full_eligible:
        allowed_mode = "light_background"
        reasons.append(f"Hardware tier {tier}. Máximo light_background.")
    # --- Balanced por hardware medium ---
    elif tier == "medium" and not slow_full_eligible:
        allowed_mode = "balanced_background"
        reasons.append(
            f"Hardware tier {tier} con AC y Ollama OK. Máximo balanced_background."
        )
    # --- Full local por high ---
    elif tier == "high" and blood_ok and (ac is not False):
        allowed_mode = "full_local_guarded"
        reasons.append(
            f"Hardware tier {tier} con AC y Ollama Blood activa. Full local guarded permitido."
        )
    elif not slow_full_eligible:
        allowed_mode = "balanced_background"
        reasons.append(f"Hardware tier {tier}, recursos suficientes. Modo balanced.")

    # Aplica el techo de RAM. Va al final a propósito: cualquier rama anterior
    # pudo haber negado un modo alto (tier, falta de AC, temperatura), pero
    # ninguna debe levantar el techo que la RAM impone.
    if ram_ceiling is not None and WORK_MODE_RANK.get(
        allowed_mode, 0
    ) > WORK_MODE_RANK.get(ram_ceiling, 0):
        reasons.append(f"Tope de RAM aplicado: {allowed_mode} -> {ram_ceiling}.")
        allowed_mode = ram_ceiling

    return _build_decision(
        allowed_mode, requested_mode, reasons, downgrades, resource_probe, ollama_blood
    )


def _build_decision(
    allowed_mode: str,
    requested_mode: str | None,
    reasons: list[str],
    downgrades: list[str],
    probe: dict[str, Any],
    blood: dict[str, Any],
) -> dict[str, Any]:
    requested = requested_mode or "observe_only"
    # Legacy mission execution requests need the same resource ceiling as
    # balanced work. Unknown modes must not be treated as rank zero.
    canonical = "balanced_background" if requested == "execute_missions" else requested
    if canonical not in WORK_MODE_RANK:
        effective_mode = "blocked"
        reasons.append(f"Modo solicitado desconocido: {requested}.")
    elif WORK_MODE_RANK[canonical] > WORK_MODE_RANK[allowed_mode]:
        effective_mode = allowed_mode
        reasons.append(
            f"Modo solicitado '{requested}' excede permitido '{allowed_mode}'. Degradado."
        )
    else:
        effective_mode = canonical

    can_embed = bool(blood.get("can_embed"))
    can_reason = bool(blood.get("can_reason"))
    can_nourish = (
        effective_mode
        in (
            "balanced_background",
            "full_local",
            "full_local_guarded",
            "execute_missions",
        )
        and can_reason
    )
    can_evaluate = (
        effective_mode
        in (
            "light_background",
            "balanced_background",
            "full_local",
            "full_local_guarded",
        )
        and can_reason
    )
    can_consolidate = (
        effective_mode in ("full_local", "full_local_guarded") and can_reason
    )
    can_workers = effective_mode in (
        "light_background",
        "balanced_background",
        "full_local",
        "full_local_guarded",
        "execute_missions",
    )
    # Provider availability is not permission to start a model workload.
    can_run_embeddings = can_embed and can_workers
    can_write = effective_mode in (
        "balanced_background",
        "full_local",
        "full_local_guarded",
    )
    can_write_repo = False
    # Shell libre permanece deshabilitado. Safe Shell es una capacidad aparte
    # y solo ejecuta entradas fijas, confinadas y auditadas.
    can_shell = False
    can_safe_shell = effective_mode == "full_local_guarded"
    can_test = effective_mode in ("full_local", "full_local_guarded")
    can_build = effective_mode in ("full_local", "full_local_guarded")

    blocked: list[str] = []
    allowed_actions: list[str] = ["read_project", "publish_events", "record_heartbeat"]

    if effective_mode in (
        "observe_only",
        "light_background",
        "balanced_background",
        "full_local",
        "full_local_guarded",
    ):
        allowed_actions.append("observe_bodega")
    if effective_mode in (
        "light_background",
        "balanced_background",
        "full_local",
        "full_local_guarded",
        "execute_missions",
    ):
        allowed_actions.append("run_workers")
    if effective_mode in (
        "balanced_background",
        "full_local",
        "full_local_guarded",
        "execute_missions",
    ):
        allowed_actions.append("run_neuron_nutrition")
        allowed_actions.append("write_runs")
        allowed_actions.append("write_artifacts")
    if effective_mode in ("full_local", "full_local_guarded"):
        allowed_actions.append("evaluate_learning")
        allowed_actions.append("consolidate_stable")
        allowed_actions.append("run_tests")
        allowed_actions.append("run_build")
    if can_safe_shell:
        allowed_actions.append("run_safe_shell")
    if can_run_embeddings:
        allowed_actions.append("semantic_embedding")
    else:
        blocked.append("semantic_embedding")

    # Bloqueos explícitos
    if not can_workers:
        blocked.append("run_workers")
    if not can_nourish:
        blocked.append("neuron_nutrition")
    if not can_evaluate:
        blocked.append("learning_evaluation")
    if not can_consolidate:
        blocked.append("stable_consolidation")
    if not can_write:
        blocked.append("write_repo")
    if not can_shell:
        blocked.append("run_shell")
    if not can_safe_shell:
        blocked.append("run_safe_shell")
    if not can_test:
        blocked.append("run_tests")
    if not can_build:
        blocked.append("run_build")

    blocked.append("modify_identity_core")

    return {
        "status": "ok",
        "requested_mode": requested,
        "allowed_mode": allowed_mode,
        "effective_mode": effective_mode,
        "reason": "; ".join(filter(None, reasons)),
        "can_run_ollama": can_reason,
        "embedding_provider_available": can_embed,
        "can_run_embeddings": can_run_embeddings,
        "can_run_workers": can_workers,
        "can_nourish_neurons": can_nourish,
        "can_evaluate_learning": can_evaluate,
        "can_consolidate_stable": can_consolidate,
        "can_write_artifacts": can_write,
        "can_write_repo": can_write_repo,
        "can_run_shell": can_shell,
        "can_run_safe_shell": can_safe_shell,
        "can_run_tests": can_test,
        "can_run_build": can_build,
        "can_research_web": effective_mode == "full_local_guarded",
        "blocked_actions": blocked,
        "allowed_actions": allowed_actions,
        "safety": {
            "identity_core_protected": True,
            "requires_human_approval_for_repo_write": True,
            "shell_whitelist_only": True,
            "safe_shell_without_human_approval": can_safe_shell,
            "web_research_explicit_only": True,
            "web_findings_are_evidence_not_stable_memory": True,
        },
    }
