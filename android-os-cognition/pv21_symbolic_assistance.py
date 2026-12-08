"""Isolated, bounded Python-expression resolver. Never eval or exec user code."""

import ast
import hashlib
import json


def resolve(expression):
    """Resolve only four explicit AST shapes using bounded native arithmetic."""
    if not isinstance(expression, str):
        raise TypeError("expression must be text")
    if not expression.strip() or len(expression.encode()) > 128:
        return {"status": "unsupported"}
    try:
        node = ast.parse(expression, mode="eval").body
    except (SyntaxError, ValueError):
        return {"status": "unsupported"}
    rule = None
    if (
        isinstance(node, ast.BinOp)
        and isinstance(node.left, ast.Constant)
        and isinstance(node.right, ast.Constant)
        and type(node.left.value) is int
        and type(node.right.value) is int
    ):
        left, right = node.left.value, node.right.value
        if isinstance(node.op, ast.Pow) and 0 <= left <= 100 and 0 <= right <= 8:
            value = left**right
            rule = "bounded_integer_power"
        elif (
            isinstance(node.op, ast.FloorDiv)
            and 0 <= left <= 1000000
            and 1 <= right <= 1000000
        ):
            value = left // right
            rule = "bounded_integer_floor_division"
    elif (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and not node.keywords
        and len(node.args) == 1
    ):
        arg = node.args[0]
        if (
            node.func.id == "len"
            and isinstance(arg, ast.Constant)
            and type(arg.value) is str
        ):
            value = len(arg.value)
            rule = "literal_string_length"
        elif (
            node.func.id == "sum"
            and isinstance(arg, ast.Call)
            and isinstance(arg.func, ast.Name)
            and arg.func.id == "range"
            and not arg.keywords
            and len(arg.args) == 1
            and isinstance(arg.args[0], ast.Constant)
            and type(arg.args[0].value) is int
            and 0 <= arg.args[0].value <= 1000000
        ):
            n = arg.args[0].value
            value = n * (n - 1) // 2
            rule = "bounded_range_sum"
    if rule is None:
        return {"status": "unsupported"}
    receipt = {
        "status": "resolved",
        "value": value,
        "rule": rule,
        "expression_sha256": hashlib.sha256(expression.encode()).hexdigest(),
        "scope": "explicit_bounded_python_ast",
        "arbitrary_code_executed": False,
        "model_calls": 0,
        "learning_certified": False,
        "production_authorized": False,
    }
    receipt["sha256"] = hashlib.sha256(
        json.dumps(receipt, sort_keys=True).encode()
    ).hexdigest()
    return receipt
