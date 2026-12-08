"""Explicit opt-in route for the isolated Central experiment only."""

import re

from pv21_symbolic_assistance import resolve

PREFIX = "Calcula exactamente: "


def query(text):
    """No inference, context extraction, tool access or arbitrary execution."""
    if not isinstance(text, str) or not text.startswith(PREFIX):
        return None
    expression = text[len(PREFIX) :]
    if not re.fullmatch(r"[^\r\n]+", expression):
        return None
    receipt = resolve(expression)
    if receipt.get("status") != "resolved":
        return None
    return receipt
