"""Strict laboratory gate for a model reporting an independently verified integer.

The authoritative value is supplied by the trusted caller after tool and
lineage verification. This module does not authenticate that upstream receipt,
execute a tool, admit a competence, or certify a model.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

_LIMIT = 10**12 - 1


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


@dataclass(frozen=True, slots=True)
class ToolOutputDecision:
    value: int | None
    source: str
    schema_valid: bool
    model_agreed: bool
    reason: str


def gate_tool_output(
    raw: str, *, verified_value: int | None
) -> ToolOutputDecision:
    """Return only the trusted value or abstain; never substitute a model guess."""
    if verified_value is not None and (
        type(verified_value) is not int or abs(verified_value) > _LIMIT
    ):
        raise ValueError("invalid_authoritative_value")
    schema_valid = False
    model_value = None
    if isinstance(raw, str) and 0 < len(raw) <= 256:
        try:
            obj = json.loads(raw, object_pairs_hook=_unique_object)
            if type(obj) is dict and set(obj) == {"value"}:
                value = obj["value"]
                if value is None or (
                    type(value) is int and abs(value) <= _LIMIT
                ):
                    schema_valid = True
                    model_value = value
        except (ValueError, RecursionError):
            pass
    agreed = schema_valid and model_value == verified_value
    if verified_value is None:
        return ToolOutputDecision(
            None,
            "abstention",
            schema_valid,
            agreed,
            "no_verified_result",
        )
    return ToolOutputDecision(
        verified_value,
        "verified_tool",
        schema_valid,
        agreed,
        "model_agreed" if agreed else "authoritative_fallback",
    )
