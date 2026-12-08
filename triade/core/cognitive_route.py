"""Exact read-only symbolic queries, with conservative generative fallback."""

from __future__ import annotations

import re
from dataclasses import dataclass

from triade.core.architecture_contract import INTERNAL
from triade.core.symbolic_arithmetic import exact_arithmetic
from triade.core.symbolic_logic import evaluate_logic

_LABELS = {
    "central": "Central",
    "hypothalamus": "Hipotálamo",
    "bodega": "Bodega",
    "qualia": "Qualia",
    "creator": "Creadora",
    "trainer": "Formadora",
    "educator": "Educadora",
    "pv7": "PV7",
    "curiosity": "Curiosidad",
    "prompt_in": "Procesamiento de entrada",
    "prompt_out": "Procesamiento de salida",
    "memory": "Memoria",
    "indexing": "Indexación",
    "history": "Historial",
    "ontology": "Ontología",
}


@dataclass(frozen=True)
class CognitiveRoute:
    mode: str
    reason: str
    response: str = ""


def select_cognitive_route(
    text: str, *, risk: str, structured: bool = False
) -> CognitiveRoute:
    """Select only full-match symbolic queries; never execute an action."""
    if risk != "low" or structured:
        return CognitiveRoute("generative", "risk_or_output_contract")
    expression = re.fullmatch(r"/calcular ([0-9+*/() \t-]+)", text.strip())
    if expression:
        try:
            answer = exact_arithmetic(expression.group(1))
        except ValueError as exc:
            return CognitiveRoute(
                "symbolic", "arithmetic_error", f"Cálculo rechazado: {exc}."
            )
        return CognitiveRoute(
            "symbolic", "exact_arithmetic", f"Resultado exacto: {answer}."
        )
    logic = re.fullmatch(
        r"/logica ((?:[A-Z]|\b(?:no|y|o)\b|[() =>\t])+)", text.strip()
    )
    if logic:
        try:
            result = evaluate_logic(logic.group(1))
        except ValueError as exc:
            return CognitiveRoute(
                "symbolic", "logic_error", f"Fórmula rechazada: {exc}."
            )
        status = str(result["status"]).replace("_", " ")
        response = f"Resultado lógico: {status}. No verifica hechos del mundo real."
        if result["counterexample"] is not None:
            response += f" Contraejemplo: {result['counterexample']}."
        return CognitiveRoute("symbolic", "propositional_logic", response)
    match = re.fullmatch(
        r"/ontologia organos (central|hipotalamo|hipotálamo|bodega|qualia)",
        text.strip().casefold(),
    )
    if match is None:
        return CognitiveRoute("generative", "no_exact_symbolic_rule")
    owner = match.group(1)
    if owner in {"hipotalamo", "hipotálamo"}:
        owner = "hypothalamus"
    labels = ", ".join(_LABELS[item] for item in INTERNAL[owner])
    return CognitiveRoute(
        "symbolic",
        "architecture_contract",
        f"Según el contrato de diseño, {_LABELS[owner]} contiene: {labels}. "
        "Esto describe la arquitectura prevista, no certifica su estado operativo.",
    )
