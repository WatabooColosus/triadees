"""Bounded local prompt-level experiment; not neuronal certification."""

from __future__ import annotations

import hashlib
from typing import Any

from triade.models.model_provider import ModelProvider
from triade.neurons.functional_evidence import CASES_BY_ID, assess_answer
from triade.neurons.functional_experiment import examination_design

MAX_LESSON_CHARS = 4000


def run_prompt_experiment(
    client: ModelProvider, *, domain: str, model: str, lesson: str
) -> dict[str, Any]:
    """Compare fresh requests; do not mutate memory, weights or assignments."""
    if not model.strip() or not lesson.strip() or len(lesson) > MAX_LESSON_CHARS:
        raise ValueError("model and bounded nonempty lesson required")
    design = examination_design(domain)
    report: dict[str, Any] = {
        "design_sha256": design["design_sha256"],
        "lesson_sha256": hashlib.sha256(lesson.encode()).hexdigest(),
        "domain": domain,
        "model": model,
        "scope": "prompt_context_effect",
        "status": "incomplete",
        "causal_neuronal_learning_proven": False,
        "promotion_allowed": False,
        "observations": [],
    }
    observations: list[dict[str, Any]] = report["observations"]
    phases = (
        ("baseline", design["baseline_cases"]),
        ("post", design["post_cases"]),
        ("transfer", design["transfer_cases"]),
    )
    for phase, cases in phases:
        for index, case_id in enumerate(cases):
            # Alternate order to limit systematic arm-order effects.
            arms = design["arms"] if index % 2 == 0 else reversed(design["arms"])
            for arm in arms:
                prompt = CASES_BY_ID[case_id].question
                if arm == "lesson" and phase != "baseline":
                    prompt = f"Material de referencia:\n{lesson}\n\nPregunta:\n{prompt}"
                options = {"temperature": 0, "seed": 41 + index, "num_predict": 48}
                result = client.generate(
                    model, prompt, options=options, use_active_peft=False
                )
                if not result.ok or result.model != model:
                    report["stop_reason"] = "provider_failure_or_model_mismatch"
                    return report
                observation = assess_answer(case_id, result.text)
                observations.append(
                    {
                        **observation,
                        "phase": phase,
                        "arm": arm,
                        "sample_index": index,
                        "seed": options["seed"],
                    }
                )
    scores = {}
    for phase, _ in phases:
        scores[phase] = {
            arm: sum(
                item["score"]
                for item in observations
                if item["phase"] == phase and item["arm"] == arm
            )
            / sum(
                1
                for item in observations
                if item["phase"] == phase and item["arm"] == arm
            )
            for arm in design["arms"]
        }
    report["scores"] = scores
    report["status"] = "completed"
    return report
