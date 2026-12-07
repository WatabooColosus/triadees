"""Experimental structured evidence resolver, not a natural language parser."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    subject: str
    relation: str
    value: str
    source: str
    negated: bool = False


@dataclass(frozen=True)
class Rule:
    domain: str
    relation: str
    alternatives: tuple[tuple[str, str], ...]


def resolve(
    rule: Rule, *, subject: str, facts: tuple[Fact, ...]
) -> dict[str, object]:
    """Resolve only supported assertions, preserving provenance and uncertainty."""
    if not rule.domain or not rule.relation or not subject:
        raise ValueError("invalid query")
    mapping = dict(rule.alternatives)
    if (
        not mapping
        or len(mapping) != len(rule.alternatives)
        or len(set(mapping.values())) != len(mapping)
        or any(not k or not v for k, v in mapping.items())
    ):
        raise ValueError("ambiguous rule")
    selected = [
        fact
        for fact in facts
        if fact.subject == subject
        and fact.relation == rule.relation
        and fact.value in mapping
        and fact.source.strip()
    ]
    positive = {fact.value for fact in selected if not fact.negated}
    negative = {fact.value for fact in selected if fact.negated}
    conflict = positive & negative
    if conflict or len(positive) > 1:
        status = "contradictory"
        answer = None
    elif not positive:
        status = "unknown"
        answer = None
    else:
        status = "known"
        answer = mapping[next(iter(positive))]
    return {
        "domain": rule.domain,
        "subject": subject,
        "status": status,
        "answer": answer,
        "sources": sorted({fact.source for fact in selected}),
        "positive": sorted(positive),
        "negative": sorted(negative),
        "production_activated": False,
        "weights_changed": False,
    }
