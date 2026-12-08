"""Bounded truth-table evaluation with explicit propositional premises."""

from __future__ import annotations

import ast
import itertools
import re

MAX_CHARS = 160
MAX_VARIABLES = 6
MAX_NODES = 48


def _parse(text: str) -> ast.expr:
    if not re.fullmatch(r"(?:[A-Z]|\b(?:no|y|o)\b|[() \t])+", text):
        raise ValueError("símbolos lógicos no admitidos")
    translated = re.sub(
        r"\b(no|y|o)\b",
        lambda match: {"no": "not", "y": "and", "o": "or"}[match[0]],
        text,
    )
    try:
        tree = ast.parse(translated.strip(), mode="eval")
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("fórmula inválida") from exc
    nodes = list(ast.walk(tree))
    if len(nodes) > MAX_NODES or any(
        type(node)
        not in (
            ast.Expression,
            ast.Name,
            ast.Load,
            ast.BoolOp,
            ast.And,
            ast.Or,
            ast.UnaryOp,
            ast.Not,
        )
        for node in nodes
    ):
        raise ValueError("fórmula fuera de la gramática")
    if any(
        isinstance(node, ast.Name) and not re.fullmatch(r"[A-Z]", node.id)
        for node in nodes
    ):
        raise ValueError("variable inválida")
    return tree.body


def _value(node: ast.expr, assignment: dict[str, bool]) -> bool:
    if isinstance(node, ast.Name):
        return assignment[node.id]
    if isinstance(node, ast.UnaryOp):
        return not _value(node.operand, assignment)
    if isinstance(node, ast.BoolOp):
        values = (_value(child, assignment) for child in node.values)
        return all(values) if isinstance(node.op, ast.And) else any(values)
    raise ValueError("fórmula inválida")


def evaluate_logic(expression: str) -> dict[str, object]:
    """Classify a formula or test entailment, not the truth of real-world claims."""
    if not 1 <= len(expression) <= MAX_CHARS:
        raise ValueError("longitud fuera del límite")
    parts = expression.split("=>")
    if len(parts) > 2:
        raise ValueError("solo se admite una conclusión")
    formulas = [_parse(part.strip()) for part in parts]
    variables = sorted(
        {
            node.id
            for formula in formulas
            for node in ast.walk(formula)
            if isinstance(node, ast.Name)
        }
    )
    if len(variables) > MAX_VARIABLES:
        raise ValueError("demasiadas variables")
    rows = 0
    satisfied = 0
    counterexample = None
    for values in itertools.product((False, True), repeat=len(variables)):
        assignment = dict(zip(variables, values, strict=True))
        rows += 1
        if not _value(formulas[0], assignment):
            continue
        satisfied += 1
        if (
            len(formulas) == 2
            and not _value(formulas[1], assignment)
            and counterexample is None
        ):
            counterexample = assignment
    if len(formulas) == 2:
        status = (
            "premisas_inconsistentes"
            if not satisfied
            else "no_se_deduce"
            if counterexample is not None
            else "se_deduce"
        )
    else:
        status = (
            "contradiccion"
            if not satisfied
            else "tautologia"
            if satisfied == rows
            else "contingente"
        )
    return {
        "status": status,
        "assignments_checked": rows,
        "satisfying_premises": satisfied,
        "counterexample": counterexample,
        "real_world_truth_verified": False,
    }
