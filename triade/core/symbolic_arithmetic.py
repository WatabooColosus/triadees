"""Bounded exact integer and rational arithmetic; never evaluates Python code."""

from __future__ import annotations

import ast
import re
from fractions import Fraction

MAX_EXPRESSION_CHARS = 128
MAX_NODES = 48
MAX_COMPONENT = 10**18


def exact_arithmetic(expression: str) -> str:
    """Accept only integer literals, parentheses and +, -, *, /."""
    if not 1 <= len(expression) <= MAX_EXPRESSION_CHARS:
        raise ValueError("longitud fuera del límite")
    if not re.fullmatch(r"[0-9+*/() \t-]+", expression):
        raise ValueError("símbolos no admitidos")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("expresión inválida") from exc
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise ValueError("complejidad fuera del límite")

    def bounded(value: Fraction) -> Fraction:
        if abs(value.numerator) > MAX_COMPONENT or value.denominator > MAX_COMPONENT:
            raise ValueError("magnitud fuera del límite")
        return value

    def visit(node: ast.AST) -> Fraction:
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return bounded(Fraction(node.value))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp):
            if not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
                raise ValueError("operador no admitido")  # noqa: TRY004
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                return bounded(left + right)
            if isinstance(node.op, ast.Sub):
                return bounded(left - right)
            if isinstance(node.op, ast.Mult):
                return bounded(left * right)
            if right == 0:
                raise ValueError("división por cero")
            return bounded(left / right)
        raise ValueError("expresión no admitida")

    return str(visit(tree.body))
