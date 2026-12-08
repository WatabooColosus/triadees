"""Convert a fixed probe report into bounded diagnostic proposals, not lessons."""

from __future__ import annotations

import hashlib
import json
import re

from pv21_knowledge_probe import CASE_IDS, VERSION

from triade.neurons.functional_evidence import CASES_BY_ID


def report_digest(report):
    """Restore v1 Python numeric schema after JSON transport."""
    body = {key: value for key, value in report.items() if key != "sha256"}
    for key in ("coverage", "accuracy_all_cases"):
        value = body.get(key)
        if type(value) not in (float, int) or not 0 <= value <= 1:
            raise ValueError("invalid ratio")
        body[key] = float(value)
    rows = body.get("cases")
    if not isinstance(rows, list):
        raise ValueError("invalid cases")
    normalized = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid case")
        row = dict(row)
        score = row.get("score")
        if score is not None:
            if type(score) not in (int, float) or score not in (0, 1):
                raise ValueError("invalid numeric score")
            row["score"] = float(score)
        normalized.append(row)
    body["cases"] = normalized
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def diagnose(report):
    """Validate internal consistency; a digest is not independent attestation."""
    if not isinstance(report, dict):
        raise TypeError("invalid report")
    digest = report_digest(report)
    if report.get("sha256") != digest or report.get("version") != VERSION:
        raise ValueError("invalid report identity")
    if report.get("scope") != "fixed_text_functional_cases_only" or any(
        report.get(key) is not False
        for key in (
            "general_knowledge_certified",
            "hardware_execution_attested",
            "learning_certified",
            "promotion_authorized",
        )
    ):
        raise ValueError("invalid report scope")
    rows = report.get("cases")
    if not isinstance(rows, list) or len(rows) != len(CASE_IDS):
        raise ValueError("invalid case count")
    domains = {}
    totals = {"pass": 0, "fail": 0, "unavailable": 0}
    for ident, row in zip(CASE_IDS, rows, strict=True):
        case = CASES_BY_ID[ident]
        if (
            not isinstance(row, dict)
            or row.get("case_id") != ident
            or row.get("domain") != case.domain
            or row.get("question_sha256")
            != hashlib.sha256(case.question.encode()).hexdigest()
        ):
            raise ValueError("invalid case identity")
        status = row.get("status")
        if status not in totals:
            raise ValueError("invalid case status")
        score = {"pass": 1, "fail": 0, "unavailable": None}[status]
        if row.get("score") != score:
            raise ValueError("invalid case score")
        if status != "unavailable" and (
            row.get("rubric") != "exact_normalized_answer"
            or not isinstance(row.get("answer_digest"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", row["answer_digest"])
        ):
            raise ValueError("missing assessment evidence")
        totals[status] += 1
        domain = domains.setdefault(
            case.domain, {"pass": [], "fail": [], "unavailable": []}
        )
        domain[status].append(ident)
    if (
        report.get("counts") != totals
        or report.get("coverage")
        != (totals["pass"] + totals["fail"]) / len(CASE_IDS)
        or report.get("accuracy_all_cases") != totals["pass"] / len(CASE_IDS)
    ):
        raise ValueError("inconsistent aggregate")
    proposals = []
    for name, cases in domains.items():
        if cases["unavailable"]:
            action = "resolve_execution_before_assessment"
        elif cases["fail"]:
            action = "diagnose_format_vs_concept_with_fresh_cases"
        else:
            action = "retain_narrow_baseline_only"
        proposals.append(
            {
                "domain": name,
                "cases": cases,
                "action": action,
                "curriculum_authorized": False,
            }
        )
    return {
        "version": "pv21-gap-analysis-v1",
        "baseline_sha256": digest,
        "proposals": proposals,
        "source_attested_by_digest": False,
        "neuron_creation_authorized": False,
        "learning_authorized": False,
        "promotion_authorized": False,
    }
