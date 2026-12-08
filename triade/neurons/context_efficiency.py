"""Bounded three-arm context comparison; no learning or promotion authority."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from typing import Any

from triade.models.model_provider import ModelProvider
from triade.neurons.functional_evidence import CASES_BY_ID, assess_answer
from triade.neurons.functional_experiment import examination_design
from triade.neurons.local_experiment import MAX_LESSON_CHARS

ARMS = ("none", "full", "compact")


def _nonnegative_int(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def compare_contexts(
    client: ModelProvider,
    *,
    domain: str,
    model: str,
    full: str,
    compact: str,
    admit: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Run fifteen sequential, matched calls; report missing metrics as unknown."""
    if (
        not model.strip()
        or not full.strip()
        or not compact.strip()
        or len(full) > MAX_LESSON_CHARS
        or len(compact) >= len(full)
    ):
        raise ValueError("comparison requires a strictly shorter compact context")
    design = examination_design(domain)
    contexts = {"none": "", "full": full, "compact": compact}
    report: dict[str, Any] = {
        "scope": "context_efficiency",
        "status": "incomplete",
        "model": model,
        "domain": domain,
        "design_sha256": design["design_sha256"],
        "context_hashes": {
            arm: hashlib.sha256(value.encode()).hexdigest()
            for arm, value in contexts.items()
        },
        "context_chars": {arm: len(value) for arm, value in contexts.items()},
        "observations": [],
        "promotion_allowed": False,
        "causal_neuronal_learning_proven": False,
        "peak_ram_verified": False,
        "energy_verified": False,
    }
    rows: list[dict[str, Any]] = report["observations"]
    cases = [*design["baseline_cases"], *design["transfer_cases"]]
    for index, case_id in enumerate(cases):
        shift = index % len(ARMS)
        for arm in ARMS[shift:] + ARMS[:shift]:
            if admit is not None and not admit():
                report["stop_reason"] = "resource_admission_denied"
                return report
            question = CASES_BY_ID[case_id].question
            context = contexts[arm]
            prompt = (
                f"Material de referencia:\n{context}\n\nPregunta:\n{question}"
                if context
                else question
            )
            started = time.perf_counter_ns()
            result = client.generate(
                model,
                prompt,
                options={"temperature": 0, "seed": 41 + index, "num_predict": 48},
                use_active_peft=False,
            )
            elapsed = time.perf_counter_ns() - started
            if not result.ok or result.model != model:
                report["stop_reason"] = "provider_failure_or_model_mismatch"
                return report
            rows.append(
                {
                    **assess_answer(case_id, result.text),
                    "arm": arm,
                    "transfer": case_id in design["transfer_cases"],
                    "wall_ns": elapsed,
                    "prompt_tokens": _nonnegative_int(result.prompt_eval_count),
                    "output_tokens": _nonnegative_int(result.eval_count),
                    "provider_total_ns": _nonnegative_int(result.total_duration),
                    "provider_load_ns": _nonnegative_int(result.load_duration),
                }
            )
    metrics = {}
    for arm in ARMS:
        samples = [row for row in rows if row["arm"] == arm]
        values: dict[str, Any] = {
            "accuracy": sum(row["score"] for row in samples) / len(samples),
            "transfer_accuracy": sum(
                row["score"] for row in samples if row["transfer"]
            )
            / len(design["transfer_cases"]),
        }
        for key in (
            "wall_ns",
            "prompt_tokens",
            "output_tokens",
            "provider_total_ns",
            "provider_load_ns",
        ):
            observed = [row[key] for row in samples if row[key] is not None]
            values[key + "_mean"] = (
                sum(observed) / len(observed) if len(observed) == len(samples) else None
            )
            values[key + "_samples"] = len(observed)
        metrics[arm] = values
    report["metrics"] = metrics
    report["status"] = "completed"
    return report
