"""Persistent isolated curriculum, one bounded native transport per turn."""

import json
from contextlib import contextmanager
from fcntl import LOCK_EX, LOCK_NB, flock
from hashlib import sha256
from pathlib import Path

from echo_evaluation import HELD_OUT
from pv31_native_capture import Capture
from pv31_native_education import PHASES, probe
from triade.models.android_native_provider import MODEL, MODEL_SHA

from triade.db import sqlite3
from triade.neurons.curriculum import operational_curriculum

STEPS = tuple((row[0], phase) for row in HELD_OUT for phase in PHASES)
EXPECTED = {row[0]: row[3] for row in HELD_OUT}
MAX_RECEIPT_BYTES = 65536
MAX_CURRICULUM_DB_BYTES = 4 * 1024 * 1024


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
        "SELECT idx,CASE WHEN length(CAST(receipt AS BLOB))<=? THEN receipt END,"
        "digest FROM curriculum_receipts ORDER BY idx LIMIT ?",
        (MAX_RECEIPT_BYTES, len(STEPS) + 1),
    ).fetchall()
    if len(rows) > len(STEPS):
        raise ValueError("curriculum receipt count exceeds contract")
    records = []
    for index, row in enumerate(rows):
        if row[1] is None:
            raise ValueError("curriculum receipt exceeds budget")
        record = json.loads(row[1])
        if row[0] != index or row[2] != _digest(record):
            raise ValueError("curriculum receipt integrity mismatch")
        _validate(record, index)
        records.append(record)
    return records


def _path(directory):
    root = Path(directory).absolute()
    if not root.is_dir() or root != root.resolve():
        raise ValueError("isolated curriculum directory required")
    path = root / "native-curriculum.sqlite3"
    for suffix in ("", "-wal", "-shm", "-journal"):
        target = path.with_name(path.name + suffix)
        if target.is_symlink() or (
            target.exists()
            and (
                not target.is_file() or target.stat().st_size > MAX_CURRICULUM_DB_BYTES
            )
        ):
            raise ValueError("invalid curriculum path or storage budget")
    return path


def _prepare(conn, base):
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
        "CREATE TABLE IF NOT EXISTS curriculum_intent "
        "(singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
        "idx INTEGER NOT NULL, digest TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO curriculum_contract VALUES(1,?)", (_encode(base),)
    )
    if conn.execute("SELECT record FROM curriculum_contract").fetchone() != (
        _encode(base),
    ):
        raise ValueError("curriculum contract changed")
    return _read(conn)


def _intent(index, base):
    return _digest({"contract": base, "index": index, "step": list(STEPS[index])})


@contextmanager
def turn_lease(directory):
    path = _path(directory).with_name("curriculum-turn.lock")
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("invalid curriculum lease")
    with path.open("ab") as lock:
        flock(lock, LOCK_EX | LOCK_NB)
        yield


def step(directory, host):
    if host.allowed() is not True or host.foregroundPending() is not False:
        return {**_contract(), "status": "DEFERRED", "reason": "authority"}
    try:
        with turn_lease(directory):
            return _step(directory, host)
    except BlockingIOError:
        return {**_contract(), "status": "DEFERRED", "reason": "turn_busy"}


def _step(directory, host):
    base = _contract()
    if host.allowed() is not True or host.foregroundPending() is not False:
        return {**base, "status": "DEFERRED", "reason": "authority"}
    path = _path(directory)
    before = int(host.getCalls())
    if before < 0:
        raise ValueError("invalid transport counter")
    # Commit intent before entering the native boundary. A crashed or uncertain
    # turn cannot be silently retried, even by a different process.
    with sqlite3.connect(path, timeout=0.25) as conn:
        records = _prepare(conn, base)
        index = len(records)
        pending = conn.execute(
            "SELECT idx,digest FROM curriculum_intent WHERE singleton=1"
        ).fetchone()
        if pending is not None:
            if index >= len(STEPS) or pending != (index, _intent(index, base)):
                raise ValueError("curriculum intent integrity mismatch")
            return {
                **base,
                "status": "BLOCKED",
                "reason": "unresolved_turn_intent",
                "completed": index,
                "model_calls": 0,
            }
        if index == len(STEPS):
            return {
                **base,
                "status": "COMPLETE",
                "completed": index,
                "receipts": records,
                "receipts_sha256": _digest(records),
            }
        if host.allowed() is not True or host.foregroundPending() is not False:
            return {**base, "status": "DEFERRED", "reason": "authority"}
        token = _intent(index, base)
        conn.execute("INSERT INTO curriculum_intent VALUES(1,?,?)", (index, token))

    case_id, phase = STEPS[index]
    capture = Capture(host)
    outcome = json.loads(probe(capture, case_id, phase))
    calls = int(host.getCalls()) - before
    with sqlite3.connect(path, timeout=0.25) as conn:
        if len(_prepare(conn, base)) != index or conn.execute(
            "SELECT idx,digest FROM curriculum_intent WHERE singleton=1"
        ).fetchone() != (index, token):
            raise ValueError("curriculum intent changed")
        if outcome["status"] == "DEFERRED" and calls == 0:
            conn.execute("DELETE FROM curriculum_intent WHERE singleton=1")
            return {**base, "completed": index, **outcome}
        if (
            outcome["status"] != "MEASURED"
            or calls != 1
            or host.allowed() is not True
            or host.foregroundPending() is not False
        ):
            return {
                **base,
                "status": "NOT_VERIFIED",
                "reason": "unresolved_turn_intent",
                "completed": index,
                "transport_calls": calls,
            }
        _validate(outcome, index)
        encoded = _encode(outcome)
        if len(encoded.encode("utf-8")) > MAX_RECEIPT_BYTES:
            raise ValueError("curriculum receipt exceeds budget")
        conn.execute(
            "INSERT INTO curriculum_receipts VALUES(?,?,?)",
            (index, encoded, _digest(outcome)),
        )
        call = {
            "index": index,
            "receipt_sha256": _digest(outcome),
            "native_call": capture.call,
        }
        raw = _encode(call)
        if capture.call is None or len(raw.encode("utf-8")) > MAX_RECEIPT_BYTES:
            raise ValueError("native capture unavailable")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS pv37_curriculum_native "
            "(idx INTEGER PRIMARY KEY, record TEXT NOT NULL, digest TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO pv37_curriculum_native VALUES(?,?,?)",
            (index, raw, _digest(call)),
        )
        if host.allowed() is not True or host.foregroundPending() is not False:
            raise ValueError("curriculum authority changed")
        conn.execute("DELETE FROM curriculum_intent WHERE singleton=1")
        return {
            **base,
            "status": "MEASURED",
            "completed": index + 1,
            "report": outcome["report"],
            "receipt_sha256": _digest(outcome),
        }


def step_json(directory, host):
    return _encode(step(str(directory), host))
