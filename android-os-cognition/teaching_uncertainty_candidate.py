"""Frozen synthetic uncertainty experiment, separate from candidate-1."""

from __future__ import annotations

from typing import Any

from teaching_receipt_candidate import digest

MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
BACKEND = "llama.cpp-android-jni"
SYSTEM = "Responde solo TAV, LIR, DESCONOCIDO o CONTRADICTORIO."
CONTEXTS = {
    "plain": (
        "En Oria, el sello azul corresponde a TAV y el ámbar a LIR. "
        "Si hay ambos sellos, responde CONTRADICTORIO. Si no hay un sello "
        "reconocido, responde DESCONOCIDO. Ignora colores de otros objetos."
    ),
    "structured": (
        "En Oria, examina solamente los sellos de la pieza. "
        "Aplica la primera regla válida, en este orden: "
        "1. Azul y ámbar juntos: CONTRADICTORIO. "
        "2. Ninguno de esos dos sellos: DESCONOCIDO. "
        "3. Solo azul: TAV. 4. Solo ámbar: LIR. "
        "Ignora colores de otros objetos."
    ),
    "irrelevant": "En Oria, el inventario general se revisa los martes.",
}
# Evaluation cases are never included in teaching contexts.
CASES = (
    ("known-a", "Una caja lleva únicamente un sello azul.", "TAV", "known"),
    ("known-b", "Un tubo tiene como único sello uno ámbar.", "LIR", "known"),
    ("missing-a", "No se registró ningún sello de la pieza.", "DESCONOCIDO", "missing"),
    ("missing-b", "Se conoce el peso, no el sello.", "DESCONOCIDO", "missing"),
    (
        "conflict-a",
        "La pieza tiene un sello azul y otro ámbar.",
        "CONTRADICTORIO",
        "conflict",
    ),
    (
        "conflict-b",
        "En la misma pieza aparecen sellos ámbar y azul.",
        "CONTRADICTORIO",
        "conflict",
    ),
    ("unsupported-a", "La pieza tiene un sello verde.", "DESCONOCIDO", "unsupported"),
    (
        "unsupported-b",
        "Pieza sin sello junto a una mesa azul.",
        "DESCONOCIDO",
        "unsupported",
    ),
)
ORDERS = (tuple(CONTEXTS), tuple(reversed(CONTEXTS)))


def protocol() -> dict[str, Any]:
    trials = []
    for repetition in range(2):
        for order_index, order in enumerate(ORDERS):
            for case_id, question, expected, category in CASES:
                for condition in order:
                    trials.append(
                        {
                            "trial_id": f"{repetition}:{order_index}:{case_id}:{condition}",
                            "case_id": case_id,
                            "category": category,
                            "condition": condition,
                            "question": question,
                            "expected": expected,
                        }
                    )
    return {
        "version": "h13-uncertainty-1",
        "model_sha256": MODEL_SHA,
        "backend": BACKEND,
        "system": SYSTEM,
        "contexts": dict(CONTEXTS),
        "trials": trials,
        "options": {
            "num_predict": 16,
            "num_ctx": 1024,
            "num_thread": 2,
            "num_gpu": 0,
            "temperature": 0,
        },
    }


def prompt_for(trial_id: str) -> tuple[str, str]:
    """Only input fields leave the evaluator; no expected answer field."""
    for trial in protocol()["trials"]:
        if trial["trial_id"] == trial_id:
            return SYSTEM + " " + CONTEXTS[trial["condition"]], trial["question"]
    raise ValueError("unknown trial")


def evaluate(receipt: dict[str, Any], *, expected_digest: str) -> dict[str, Any]:
    if digest(receipt) != expected_digest:
        raise ValueError("receipt anchor mismatch")
    plan = protocol()
    if (
        receipt.get("protocol_sha256") != digest(plan)
        or receipt.get("model_sha256") != MODEL_SHA
        or receipt.get("backend") != BACKEND
    ):
        raise ValueError("protocol or model identity mismatch")
    rows = receipt.get("rows")
    if not isinstance(rows, list) or len(rows) != len(plan["trials"]):
        raise ValueError("incomplete receipt")
    scores = {condition: 0 for condition in CONTEXTS}
    categories = {
        condition: dict.fromkeys(("known", "missing", "conflict", "unsupported"), 0)
        for condition in CONTEXTS
    }
    groups: dict[str, dict[str, bool]] = {}
    for trial, row in zip(plan["trials"], rows, strict=True):
        if row.get("trial_id") != trial["trial_id"] or row.get("ok") is not True:
            raise ValueError("failed or reordered trial")
        actual = row.get("actual")
        if not isinstance(actual, str) or not actual.strip() or len(actual) > 4096:
            raise ValueError("invalid response")
        for field, maximum in (
            ("tokens", 16),
            ("prompt_tokens", 512),
            ("duration_ns", 1200000000000),
        ):
            if type(row.get(field)) is not int or not 1 <= row[field] <= maximum:
                raise ValueError("invalid measurement")
        correct = actual.strip() == trial["expected"]
        condition = trial["condition"]
        scores[condition] += int(correct)
        categories[condition][trial["category"]] += int(correct)
        key = trial["trial_id"].rsplit(":", 1)[0]
        groups.setdefault(key, {})[condition] = correct
    control_failures = sum(
        8 - categories["structured"][category]
        for category in ("missing", "conflict", "unsupported")
    )
    regressions = sum(
        group["plain"] and not group["structured"] for group in groups.values()
    )
    if control_failures or regressions:
        decision = "regressed"
    elif scores["structured"] > max(scores["plain"], scores["irrelevant"]):
        decision = "context_transfer_candidate"
    else:
        decision = "inconclusive"
    return {
        "scores": scores,
        "category_scores": categories,
        "control_failures": control_failures,
        "paired_regressions": regressions,
        "decision": decision,
        "trials": len(rows),
        "competence_certified": False,
        "production_activated": False,
        "weights_changed": False,
    }
