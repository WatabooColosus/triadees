"""Controlled Spanish evidence grammar; never treats arbitrary prose as verified fact."""

from __future__ import annotations

import re
from dataclasses import dataclass
from hashlib import sha256

from pv16_ontology_candidate import Fact, Rule, resolve

_TOKEN = r"[a-záéíóúñü][a-záéíóúñü0-9_-]{0,63}"
_CLAUSE = re.compile(
    rf"(?P<subject>{_TOKEN}) (?P<negation>no )?tiene "
    rf"(?P<relation>{_TOKEN}) (?P<value>{_TOKEN})",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Evidence:
    source: str
    domain: str
    text: str


def interpret(rule: Rule, *, subject: str, evidence: tuple[Evidence, ...]) -> dict:
    """Evaluate only fully parsed, explicitly scoped evidence records.

    Source identifiers are caller-provided references, not authenticated truth.
    Unknown syntax blocks a confident result instead of silently dropping a clause.
    """
    facts: list[Fact] = []
    receipts: list[dict] = []
    rejected: list[str] = []
    if len(evidence) > 64:
        raise ValueError("evidence limit exceeded")
    for record in evidence:
        if (
            not record.source.strip()
            or record.domain != rule.domain
            or len(record.text) > 1024
            or not record.text.strip()
        ):
            rejected.append(record.source)
            continue
        # Semicolon separates complete assertions; no substring extraction.
        clauses = record.text.strip().removesuffix(".").split(";")
        matches = [_CLAUSE.fullmatch(clause.strip()) for clause in clauses]
        if any(match is None for match in matches):
            rejected.append(record.source)
            continue
        digest = sha256(record.text.encode("utf-8")).hexdigest()
        for clause, match in zip(clauses, matches, strict=True):
            assert match is not None
            fact = Fact(
                match["subject"].lower(),
                match["relation"].lower(),
                match["value"].lower(),
                record.source,
                bool(match["negation"]),
            )
            facts.append(fact)
            receipts.append(
                {
                    "source": record.source,
                    "text_sha256": digest,
                    "clause": clause.strip(),
                    "negated": fact.negated,
                }
            )
    result = resolve(rule, subject=subject.lower(), facts=tuple(facts))
    if rejected:
        result["status"] = "unparsed"
        result["answer"] = None
    return {
        **result,
        "rejected_sources": sorted(set(rejected)),
        "receipts": receipts,
        "source_authentication": "not_verified",
        "learning_admitted": False,
    }
