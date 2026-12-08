"""Independent, bounded verification of exact integer equalities."""

from __future__ import annotations

import hashlib
import re
from contextlib import closing
from typing import Any

from triade.core.bounded_arithmetic import evaluate_integer_expression
from triade.db import sqlite3

_MAX_CHARS = 128
_EQUALITY = re.compile(r"([0-9+*() \t-]+)=([0-9+*() \t-]+)")


def verify_claim(claim: str) -> dict[str, Any]:
    """Verify only a complete integer equality with two independent engines.

    The scope is arithmetic, not source authenticity or empirical truth.
    Unsupported claims remain unknown. No persistent database is modified.
    """
    result: dict[str, Any] = {
        "claim_sha256": hashlib.sha256(claim.encode()).hexdigest(),
        "state": "unknown",
        "scope": "integer_equality",
        "reason": "unsupported_claim",
        "truth_verified": False,
        "promotion_allowed": False,
    }
    if not 1 <= len(claim) <= _MAX_CHARS:
        return result
    match = _EQUALITY.fullmatch(claim.strip())
    if match is None or "--" in claim:
        return result
    left, right = (part.strip() for part in match.groups())
    try:
        python_values = [
            evaluate_integer_expression(expression, {})
            for expression in (left, right)
        ]
        # Only validated digits, parentheses, spaces and + - * enter this
        # private query-only connection. No identifiers, comments or literals.
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.execute("PRAGMA query_only=ON")
            row = conn.execute(f"SELECT ({left}), ({right})").fetchone()
    except (ValueError, ArithmeticError, sqlite3.Error):
        return {**result, "reason": "evaluation_unavailable"}
    if (
        row is None
        or any(type(value) is not int for value in row)
        or list(row) != python_values
    ):
        return {**result, "reason": "oracle_disagreement"}
    equal = python_values[0] == python_values[1]
    return {
        **result,
        "state": "verified" if equal else "contested",
        "reason": "independent_arithmetic_agreement",
        "truth_verified": equal,
        "claim_refuted": not equal,
        "engines": ["bounded_python_integer", "sqlite_integer"],
        "left_value": python_values[0],
        "right_value": python_values[1],
    }
