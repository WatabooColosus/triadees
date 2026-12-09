"""Persistent isolated curriculum, one bounded native transport per turn."""

import json
from hashlib import sha256
from pathlib import Path

from echo_evaluation import HELD_OUT
from pv31_native_education import PHASES, probe
from triade.models.android_native_provider import MODEL, MODEL_SHA

from triade.db import sqlite3
from triade.neurons.curriculum import operational_curriculum

STEPS = tuple((row[0], phase) for row in HELD_OUT for phase in PHASES)
EXPECTED = {row[0]: row[3] for row in HELD_OUT}


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _digest(value):
    return sha256(_encode(value).encode("utf-8")).hexdigest()


def _contract():
    return {
        "scope": "pv31_isolated_native_curriculum",
        "model": MODEL,
        "model_sha256": MODEL_SHA,
        "curriculum_sha256": operational_curriculum("response_echo")["sha256"],
        "cases_sha256": _digest(HELD_OUT),
        "steps": [list(step) for step in STEPS],
        "learning_admitted": False,
        "promotion_allowed": False,
        "native_execution_attested": False,
        "production": False,
    }


def _validate(record, index):
    case_id, phase = STEPS[index]
    report = record["report"]
    observed = report["observed"]
    expected_curriculum = (
        _contract()["curriculum_sha256"] if phase == "assisted" else None
    )
    if (
        record["status"] != "MEASURED"
        or record["transport_calls"] != 1
        or report["case_id"] != case_id
        or report["phase"] != phase
        or report["expected"] is not EXPECTED[case_id]
        or (observed is not None and type(observed) is not bool)
        or report["passed"] is not (observed is EXPECTED[case_id])
        or report["status"] != ("unscorable" if observed is None else "scored")
        or report["generation_ok"] is not True
        or report["model"] != MODEL
        or report["curriculum_sha256"] != expected_curriculum
        or type(report["generated_tokens"]) is not int
        or not 1 <= report["generated_tokens"] <= 8
        or any(
            record.get(flag) is not False
            for flag in (
                "production",
                "native_execution_attested",
                "learning_admitted",
                "promotion_allowed",
            )
        )
        or report["weights_updated"] is not False
    ):
        raise ValueError("invalid educational receipt")


def _read(conn):
    rows = conn.execute(
        "SELECT idx,receipt,digest FROM curriculum_receipts ORDER BY idx"
    ).fetchall()
    if len(rows) > len(STEPS):
        raise ValueError("curriculum receipt count exceeds contract")
    records = []
    for index, row in enumerate(rows):
        record = json.loads(row[1])
        if row[0] != index or row[2] != _digest(record):
            raise ValueError("curriculum receipt integrity mismatch")
        _validate(record, index)
        records.append(record)
    return records


def step(directory, host):
    base = _contract()
    if host.allowed() is not True or host.foregroundPending() is not False:
        return {**base, "status": "DEFERRED", "reason": "authority"}
    root = Path(directory).absolute()
    if not root.is_dir() or root != root.resolve():
        raise ValueError("isolated curriculum directory required")
    path = root / "native-curriculum.sqlite3"
    if path.is_symlink():
        raise ValueError("invalid curriculum path")
    with sqlite3.connect(path, timeout=0.25) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS curriculum_contract "
            "(singleton INTEGER PRIMARY KEY CHECK(singleton=1), record TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS curriculum_receipts "
            "(idx INTEGER PRIMARY KEY, receipt TEXT NOT NULL, digest TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT OR IGNORE INTO curriculum_contract VALUES(1,?)", (_encode(base),)
        )
        if conn.execute("SELECT record FROM curriculum_contract").fetchone() != (
            _encode(base),
        ):
            raise ValueError("curriculum contract changed")
        records = _read(conn)
        index = len(records)
        if index == len(STEPS):
            return {
                **base,
                "status": "COMPLETE",
                "completed": index,
                "receipts": records,
                "receipts_sha256": _digest(records),
            }
        case_id, phase = STEPS[index]
        outcome = json.loads(probe(host, case_id, phase))
        if outcome["status"] != "MEASURED":
            return {**base, "completed": index, **outcome}
        if host.allowed() is not True or host.foregroundPending() is not False:
            return {**base, "status": "NOT_VERIFIED", "completed": index}
        _validate(outcome, index)
        conn.execute(
            "INSERT INTO curriculum_receipts VALUES(?,?,?)",
            (index, _encode(outcome), _digest(outcome)),
        )
        return {
            **base,
            "status": "MEASURED",
            "completed": index + 1,
            "report": outcome["report"],
            "receipt_sha256": _digest(outcome),
        }


def step_json(directory, host):
    return _encode(step(str(directory), host))
