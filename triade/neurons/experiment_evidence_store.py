"""Local experimental receipts; not stable memory or verified learning."""

from __future__ import annotations

import hashlib
import json
import re
from contextlib import closing
from pathlib import Path
from typing import Any

from triade.db import sqlite3
from triade.neurons.functional_evidence import CASES_BY_ID, VERSION
from triade.neurons.functional_experiment import examination_design


def _digest(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def validate_receipt(report: dict[str, Any]) -> None:
    """Check consistency, not authenticity of the provider or learning."""
    design = examination_design(report["domain"])
    if (
        report.get("design_sha256") != design["design_sha256"]
        or report.get("scope") != "prompt_context_effect"
        or report.get("causal_neuronal_learning_proven") is not False
        or report.get("promotion_allowed") is not False
        or report.get("status") != "completed"
        or not isinstance(report.get("model"), str)
        or not report["model"].strip()
        or not re.fullmatch(r"[0-9a-f]{64}", str(report.get("lesson_sha256")))
    ):
        raise ValueError("invalid experimental receipt")
    expected: list[tuple[str, str, int, str]] = []
    for phase, key in (
        ("baseline", "baseline_cases"),
        ("post", "post_cases"),
        ("transfer", "transfer_cases"),
    ):
        for index, case in enumerate(design[key]):
            arms = design["arms"] if index % 2 == 0 else reversed(design["arms"])
            expected.extend((phase, case, index, arm) for arm in arms)
    rows = report.get("observations")
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError("incomplete observations")
    for row, (phase, case, index, arm) in zip(rows, expected, strict=True):
        if (
            row.get("phase") != phase
            or row.get("case_id") != case
            or row.get("sample_index") != index
            or row.get("arm") != arm
            or row.get("seed") != 41 + index
            or row.get("version") != VERSION
            or row.get("domain") != CASES_BY_ID[case].domain
            or row.get("score") not in (0.0, 1.0)
            or row.get("pass") is not (row["score"] == 1.0)
            or not re.fullmatch(r"[0-9a-f]{64}", str(row.get("answer_digest")))
        ):
            raise ValueError("observation does not match frozen design")
    for phase in ("baseline", "post", "transfer"):
        for arm in design["arms"]:
            scores = [
                row["score"]
                for row in rows
                if row["phase"] == phase and row["arm"] == arm
            ]
            if report["scores"][phase][arm] != sum(scores) / len(scores):
                raise ValueError("inconsistent reported score")


class ExperimentEvidenceStore:
    """Separate local SQLite sidecar; never opens the main Bodega for writing."""

    def __init__(self, db_path: str | Path) -> None:
        db = Path(db_path).resolve()
        if not db.is_file():
            raise ValueError("existing Bodega required")
        self.path = db.with_name(db.name + ".experiment-evidence.sqlite3")

    def record(self, report: dict[str, Any]) -> str:
        validate_receipt(report)
        receipt = _digest(report)
        payload = json.dumps(report, sort_keys=True, allow_nan=False)
        with closing(sqlite3.connect(self.path, timeout=2)) as conn, conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS experiment_receipts (
                receipt TEXT PRIMARY KEY, payload TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"""
            )
            conn.execute(
                "INSERT OR IGNORE INTO experiment_receipts(receipt,payload) VALUES (?,?)",
                (receipt, payload),
            )
        return receipt

    def read(self, receipt: str) -> dict[str, Any] | None:
        if not self.path.is_file():
            return None
        with closing(
            sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=2)
        ) as conn:
            row = conn.execute(
                "SELECT payload FROM experiment_receipts WHERE receipt=?", (receipt,)
            ).fetchone()
        if row is None:
            return None
        report = json.loads(row[0])
        if _digest(report) != receipt:
            raise ValueError("receipt integrity mismatch")
        validate_receipt(report)
        return {
            "receipt": receipt,
            "provenance": "local_report_not_attested",
            "report": report,
        }
