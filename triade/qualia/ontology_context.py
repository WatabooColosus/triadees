"""Bounded experimental context projection with explicit provenance."""

from __future__ import annotations

import hashlib
import re
from typing import Any

MAX_CONTEXT_CHARS = 1600
MIN_CONTEXT_CHARS = 128


def _terms(text: str) -> set[str]:
    return {word for word in re.findall(r"\w+", text.casefold()) if len(word) >= 4}


def compact_context(
    materials: list[dict[str, str]],
    *,
    objective: str,
    max_chars: int = 800,
) -> dict[str, Any]:
    """Select whole claims, deduplicate exact text, and retain source mapping.

    Relevance is lexical, not semantic truth. The budget counts characters,
    not tokenizer tokens. No claim is rewritten or cut to fit.
    """
    if not MIN_CONTEXT_CHARS <= max_chars <= MAX_CONTEXT_CHARS:
        raise ValueError("context character budget out of range")
    if not 1 <= len(materials) <= 5 or len(objective) > 4000:
        raise ValueError("invalid bounded context input")
    grouped: dict[str, list[dict[str, str]]] = {}
    seen: set[str] = set()
    for material in materials:
        ident = material["candidate_id"]
        claim = material["claim"]
        source = material["source_ref"]
        if (
            not ident.strip()
            or ident in seen
            or not claim.strip()
            or len(claim) > 280
            or not source.strip()
        ):
            raise ValueError("invalid context material")
        seen.add(ident)
        grouped.setdefault(claim, []).append(
            {"candidate_id": ident, "source_ref": source}
        )
    terms = _terms(objective)
    ordered = sorted(grouped, key=lambda claim: -len(_terms(claim) & terms))
    header = "Material candidato, no verificado; usar solo como referencia."
    lines = [header]
    selected: list[dict[str, Any]] = []
    omitted: list[str] = []
    for claim in ordered:
        line = f"- {claim}"
        refs = grouped[claim]
        if len("\n".join([*lines, line])) <= max_chars:
            lines.append(line)
            selected.append({"claim": claim, "sources": refs})
        else:
            omitted.extend(ref["candidate_id"] for ref in refs)
    if not selected:
        raise ValueError("no complete claim fits context budget")
    context = "\n".join(lines)
    original = "\n".join(f"- {item['claim']}" for item in materials)
    return {
        "context": context,
        "context_sha256": hashlib.sha256(context.encode()).hexdigest(),
        "selected": selected,
        "omitted_candidate_ids": omitted,
        "original_chars": len(original),
        "context_chars": len(context),
        "budget_chars": max_chars,
        "truth_verified": False,
        "promotion_allowed": False,
        "selection": "exact_dedup_and_objective_term_overlap",
    }
