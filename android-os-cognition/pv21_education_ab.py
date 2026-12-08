"""Controlled context-assistance experiment; no weight updates or learning claim."""

import hashlib
import json
import re

from triade.models.android_native_provider import MODEL, AndroidNativeProvider

SYSTEM = "Responde en español. Devuelve únicamente el número solicitado."
CONDITIONS = ("baseline", "irrelevant", "lesson")
MATERIAL = {
    "baseline": "",
    "irrelevant": (
        "Python permite escribir comentarios después de #. "
        "Los nombres de variables distinguen mayúsculas y minúsculas."
    ),
    "lesson": (
        "range(n) enumera desde cero hasta n-1. sum suma sus elementos. "
        "len cuenta elementos. ** calcula potencias. // es división entera. "
        "Ejemplos: sum(range(3))=3; len('xy')=2; 3**2=9; 7//2=3."
    ),
}
CASES = (
    ("sum", "¿Qué retorna sum(range(6)) en Python?", str(sum(range(6)))),
    ("length", "¿Qué retorna len('casa') en Python?", str(len("casa"))),
    ("power", "¿Qué retorna 4**2 en Python?", str(4**2)),
    ("division", "¿Qué retorna 17//3 en Python?", str(17 // 3)),
)


def classify(answer, expected):
    """Accept only a complete numeric response or a narrow equivalent wrapper."""
    if answer.strip() == expected:
        return "exact"
    match = re.fullmatch(
        r"(?:la respuesta es|el resultado es|retorna|devuelve)\s+(-?\d+)\.?",
        answer.strip().casefold(),
    )
    if match and match.group(1) == expected:
        return "format_only"
    if re.fullmatch(r"-?\d+", answer.strip()) or match:
        return "wrong_value"
    return "unresolved"


def evaluate(generate):
    rows = []
    for index, (case, question, expected) in enumerate(CASES):
        # Rotate condition order to reduce a fixed warmup/order confound.
        order = CONDITIONS[index % 3 :] + CONDITIONS[: index % 3]
        for condition in order:
            material = MATERIAL[condition]
            prompt = (
                "Material de referencia: " + material + "\n" if material else ""
            ) + question
            answer = generate(SYSTEM, prompt)
            status = (
                classify(answer, expected) if isinstance(answer, str) else "unavailable"
            )
            rows.append(
                {
                    "case": case,
                    "condition": condition,
                    "status": status,
                    "answer": answer,
                    "expected": expected,
                    "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                }
            )
    counts = {
        condition: {
            status: sum(
                row["condition"] == condition and row["status"] == status
                for row in rows
            )
            for status in (
                "exact",
                "format_only",
                "wrong_value",
                "unresolved",
                "unavailable",
            )
        }
        for condition in CONDITIONS
    }
    return {
        "version": "pv21-education-context-ab-v1",
        "rows": rows,
        "counts": counts,
        "scope": "four_python_text_cases_context_assistance",
        "weights_changed": False,
        "learning_certified": False,
        "promotion_authorized": False,
        "production_learning": False,
    }


def probe(transport):
    """Only the isolated test runner invokes the actual native provider."""
    before = int(transport.getCalls())
    provider = AndroidNativeProvider(
        lambda system, prompt, limit: str(transport.generate(system, prompt, limit))
    )

    def generate(system, prompt):
        result = provider.generate(
            MODEL, prompt, system=system, options={"num_predict": 24}
        )
        return result.text if result.ok else None

    report = evaluate(generate)
    report["transport_calls"] = int(transport.getCalls()) - before
    return json.dumps(report, ensure_ascii=False, sort_keys=True)
