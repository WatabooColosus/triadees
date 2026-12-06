"""Experimental, read-only procedural executor for authorized local knowledge.

This adapter computes a candidate answer; it does not certify competence,
activate neurons, update stable memory, or replace the independent evaluator.
"""

from __future__ import annotations

import ast
import hashlib
import re
from pathlib import Path
from typing import Any

from triade.core.bounded_arithmetic import evaluate_integer_expression
from triade.db import sqlite3
from triade.learning.knowledge_probe import _schema_provenance
from triade.learning.retrieval import LearningRetriever

_EQUATION = re.compile(
    r"\b([a-zA-Z_]\w*)\s*=\s*([a-zA-Z0-9_()+*%/\s-]+)\."
)


def execute_symbolic_transfer(
    retriever: LearningRetriever,
    *,
    query: str,
    candidate_id: str,
    run_id: str,
) -> dict[str, Any]:
    """Retrieve, attest and execute one bounded rule, or abstain.

    The caller controls the retrieval policy. A fresh retrieval decision is
    persisted, including negative controls. No reference answer is consumed.
    """
    if not isinstance(query, str) or not 0 < len(query) <= 8192:
        raise ValueError("invalid_symbolic_query")
    decision = retriever.retrieve_decision(
        query, run_id=run_id, only_candidate_ids={candidate_id}
    )
    receipt_id = retriever.persist_decision(decision)
    result: dict[str, Any] = {
        "run_id": run_id,
        "routing_decision_id": decision.routing_decision_id,
        "retrieval_receipt_id": receipt_id,
        "injected_ids": decision.injected_ids,
        "status": "UNKNOWN",
        "competence_certified": False,
        "activated": False,
    }
    if len(decision.matches) != 1:
        return result
    match = decision.matches[0]
    if (
        match.candidate_id != candidate_id
        or candidate_id not in decision.authorized_ids
        or candidate_id not in decision.injected_ids
        or len(match.content) > 8192
    ):
        return {**result, "status": "UNAUTHORIZED"}
    if hashlib.sha256(match.content.encode()).hexdigest() != match.content_hash:
        return {**result, "status": "SOURCE_CHANGED"}

    def current_source_matches() -> bool:
        path = Path(retriever.db_path).absolute()
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as conn:
            row = conn.execute(
                "SELECT content,source_ref,status FROM learning_queue WHERE candidate_id=?",
                (candidate_id,),
            ).fetchone()
        return (
            row is not None
            and tuple(row) == (match.content, match.source_ref, match.status)
            and match.status in retriever.allowed_states
            and _schema_provenance(path, match.source_ref, match.content)
        )

    if not current_source_matches():
        return {**result, "status": "SOURCE_UNVERIFIED"}
    equations = list(_EQUATION.finditer(match.content))
    if len(equations) != 1:
        return {**result, "status": "AMBIGUOUS"}
    field, expression = equations[0].group(1), equations[0].group(2).strip()
    try:
        tree = ast.parse(expression, mode="eval")
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        if len(names) != 1 or not any(
            isinstance(node, ast.BinOp) for node in ast.walk(tree)
        ):
            return {**result, "status": "UNSUPPORTED"}
        variable = next(iter(names))
        if variable == field or not re.search(r"\b" + re.escape(field) + r"\b", query):
            return {**result, "status": "UNBOUND_QUERY"}
        values = re.findall(
            r"\b" + re.escape(variable) + r"\s*=\s*(-?\d{1,5})\b", query
        )
        if len(values) != 1 or abs(int(values[0])) > 10000:
            return {**result, "status": "UNBOUND_QUERY"}
        value = evaluate_integer_expression(expression, {variable: int(values[0])})
    except (ArithmeticError, ValueError, SyntaxError, RecursionError):
        return {**result, "status": "UNSUPPORTED"}
    if not current_source_matches():
        return {**result, "status": "SOURCE_CHANGED"}
    return {
        **result,
        "status": "COMPUTED_UNVERIFIED",
        "candidate_id": candidate_id,
        "candidate_hash": match.content_hash,
        "expression": expression,
        "value": value,
    }
