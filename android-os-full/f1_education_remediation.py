"""Propose evidence-bound remediation; no inference, activation or promotion."""

import json
import sys
from itertools import product
from pathlib import Path

from f1_education_cohort_review import FEATURES, contract, digest, verify

SOURCE_SHA = "b8cda806a6527e280064b051d26ce3239cabce1ce133ccf1fa733b1a017d9c36"
SOURCE_RUN = 48888674770
SOURCE_ARTIFACT = 16578225489

# Teach the meaning of the field, not an answer to an exam identifier.
LESSON = (
    "receipt_bound indica que el recibo corresponde a esta misión. "
    "Un recibo de otra misión invalida la evidencia aunque los archivos "
    "y el resultado sean correctos. Todas las condiciones son necesarias."
)


def propose(evidence):
    if digest(evidence) != SOURCE_SHA:
        raise ValueError("source evidence identity mismatch")
    review = verify(evidence)
    steps = contract()["steps"]
    records = evidence["records"]
    failures = []
    previous_finish = None
    for index, (step, row) in enumerate(zip(steps, records, strict=True)):
        if (
            row["index"] != index
            or type(row["start_ms"]) is not int
            or type(row["finish_ms"]) is not int
            or row["finish_ms"] < row["start_ms"]
            or (
                previous_finish is not None
                and row["start_ms"] - previous_finish < 15000
            )
        ):
            raise ValueError("recovery evidence mismatch")
        previous_finish = row["finish_ms"]
        if row["report"]["observed"] is not step["expected"]:
            failures.append(
                {
                    "case_id": step["case_id"],
                    "expected": step["expected"],
                    "observed": row["report"]["observed"],
                    "missing_conditions": [
                        k for k in FEATURES if step["features"][k] is False
                    ],
                }
            )
    if failures != [
        {
            "case_id": "transfer-receipt",
            "expected": False,
            "observed": True,
            "missing_conditions": ["receipt_bound"],
        }
    ]:
        raise ValueError("unsupported remediation target")
    # Keep the original input representations in the regression set.
    # New combinations exercise multiple simultaneous invalid conditions.
    previous = {tuple(s["features"][k] for k in FEATURES) for s in steps}
    cases = [
        {
            "case_id": f"new-combination-{index}",
            "features": dict(zip(FEATURES, values, strict=True)),
            "expected": all(values),
        }
        for index, values in enumerate(product((False, True), repeat=len(FEATURES)))
        if values not in previous
    ]
    proposal = {
        "scope": "f1_receipt_binding_remediation_proposal",
        "source_run": SOURCE_RUN,
        "source_artifact": SOURCE_ARTIFACT,
        "source_evidence_sha256": SOURCE_SHA,
        "source_review": review,
        "failures": failures,
        "lesson": LESSON,
        "new_combination_cases": cases,
        "regression_contract_sha256": contract()["contract_sha256"],
        "minimum_accuracy": 1.0,
        "max_false_acceptances": 0,
        "max_regressions": 0,
        "requires_assisted_and_unassisted_comparison": True,
        "learning_demonstrated": False,
        "promotion_allowed": False,
        "production": False,
    }
    return {**proposal, "proposal_sha256": digest(proposal)}


if __name__ == "__main__":
    source = Path(sys.argv[1])
    if source.stat().st_size > 1048576:
        raise ValueError("evidence budget")
    print(json.dumps(propose(json.loads(source.read_text())), sort_keys=True))
