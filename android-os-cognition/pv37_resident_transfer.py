"""Persistent resident transfer acquisition; no candidate admission or promotion."""

import json

from pv31_independent_review import digest
from pv31_native_curriculum import (
    MAX_RECEIPT_BYTES,
    STEPS,
    _contract,
    _encode,
    _path,
    _read,
    turn_lease,
)
from pv31_native_transfer import step_json
from pv31_transfer_evaluation import CASES, manifest
from pv31_transfer_review import validate_record
from pv33_activity_gate import assess
from pv35_resident_central import direct
from pv35_resident_qualia import observe

from triade.db import sqlite3


class Capture:
    def __init__(self, host):
        self.host = host
        self.call = None

    def __getattr__(self, name):
        return getattr(self.host, name)

    def generate(self, system, prompt, limit):
        if self.call is not None:
            raise ValueError("transfer generation budget")
        raw = str(self.host.generate(system, prompt, limit))
        if len(raw.encode("utf-8")) > 65536:
            raise ValueError("native result budget")
        native = json.loads(raw)
        self.call = {
            key: native[key]
            for key in (
                "status",
                "model_sha256",
                "cpu_threads",
                "gpu_layers",
                "context",
                "generated_tokens",
                "prompt_tokens",
            )
        }
        self.call.update(role="educator", synthetic_answer=native["response"])
        return raw


def _state(conn, expected):
    if conn.execute("SELECT record FROM curriculum_contract").fetchone() != (
        _encode(_contract()),
    ):
        raise ValueError("curriculum contract")
    curriculum = _read(conn)
    if (
        len(curriculum) != len(STEPS)
        or digest(curriculum) != expected
        or conn.execute("SELECT idx FROM curriculum_intent").fetchone() is not None
    ):
        raise ValueError("curriculum incomplete or changed")
    contract = digest([expected, manifest()["manifest_sha256"]])
    conn.execute(
        "CREATE TABLE IF NOT EXISTS pv37_transfer_contract "
        "(singleton INTEGER PRIMARY KEY CHECK(singleton=1), digest TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS pv37_transfer_receipts "
        "(idx INTEGER PRIMARY KEY, record TEXT NOT NULL, digest TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS pv37_transfer_intent "
        "(singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
        "idx INTEGER NOT NULL, digest TEXT NOT NULL)"
    )
    conn.execute("INSERT OR IGNORE INTO pv37_transfer_contract VALUES(1,?)", (contract,))
    if conn.execute("SELECT digest FROM pv37_transfer_contract").fetchone() != (
        contract,
    ):
        raise ValueError("transfer contract")
    rows = conn.execute(
        "SELECT idx,CASE WHEN length(CAST(record AS BLOB))<=? THEN record END,"
        "digest FROM pv37_transfer_receipts ORDER BY idx LIMIT ?",
        (MAX_RECEIPT_BYTES, len(CASES) + 1),
    ).fetchall()
    if len(rows) > len(CASES):
        raise ValueError("transfer count")
    for index, row in enumerate(rows):
        record = json.loads(row[1])
        if row[0] != index or row[2] != digest(record):
            raise ValueError("transfer integrity")
        validate_record(index, record)
    pending = conn.execute("SELECT idx,digest FROM pv37_transfer_intent").fetchone()
    return contract, len(rows), pending


def acquire(directory, host):
    base = {
        "scope": "pv37_resident_transfer",
        "production": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "native_execution_attested": False,
    }

    def result(status, reason, calls=0, **extra):
        return {**base, "status": status, "reason": reason, "model_calls": calls, **extra}

    started = False
    try:
        decision = direct(directory, host)
        if (
            decision["status"] != "candidate_ready"
            or decision["recovery_required"]
            or decision["selected_mission"]["owner"] != "independent_verification"
            or assess(host, "education")["status"] != "REVIEW_READY"
        ):
            return result("DEFERRED", "central_or_admission")
        observation = observe(directory, host)
        if (
            observation["status"] != "hypothesis_ready"
            or observation["observation_sha256"] != decision["observation_sha256"]
        ):
            return result("DEFERRED", "central_changed")
        expected = observation["observation"]["receipts_sha256"]
        path = _path(directory)
        with turn_lease(directory):
            with sqlite3.connect(path, timeout=0.25) as conn:
                conn.execute("BEGIN IMMEDIATE")
                contract, index, pending = _state(conn, expected)
                if pending is not None:
                    return result(
                        "BLOCKED", "uncertain_transfer_intent", completed=index
                    )
                if index == len(CASES):
                    return result("COMPLETE", "review_required", completed=index)
                if direct(directory, host) != decision:
                    return result("DEFERRED", "central_changed", completed=index)
                token = digest([contract, index])
                conn.execute(
                    "INSERT INTO pv37_transfer_intent VALUES(1,?,?)", (index, token)
                )
            before = int(host.getCalls())
            started = True
            capture = Capture(host)
            receipt = json.loads(step_json(capture, index))
            calls = int(host.getCalls()) - before
            with sqlite3.connect(path, timeout=0.25) as conn:
                conn.execute("BEGIN IMMEDIATE")
                if _state(conn, expected) != (contract, index, (index, token)):
                    raise ValueError("transfer intent changed")
                if receipt["status"] == "DEFERRED" and calls == 0:
                    conn.execute("DELETE FROM pv37_transfer_intent WHERE singleton=1")
                    return result("DEFERRED", receipt["reason"], completed=index)
                if (
                    receipt["status"] != "MEASURED"
                    or calls != 1
                    or host.allowed() is not True
                    or host.foregroundPending() is not False
                ):
                    return result("NOT_VERIFIED", "uncertain_transfer_intent", calls)
                record = {"receipt": receipt, "native_call": capture.call}
                validate_record(index, record)
                encoded = _encode(record)
                if len(encoded.encode("utf-8")) > MAX_RECEIPT_BYTES:
                    raise ValueError("transfer record budget")
                conn.execute(
                    "INSERT INTO pv37_transfer_receipts VALUES(?,?,?)",
                    (index, encoded, digest(record)),
                )
                conn.execute("DELETE FROM pv37_transfer_intent WHERE singleton=1")
                if host.allowed() is not True or host.foregroundPending() is not False:
                    raise ValueError("transfer authority changed")
                return result("MEASURED", "review_required", calls, completed=index + 1)
    except Exception:  # noqa: BLE001 - uncertain calls must not be repeated
        return result("NOT_VERIFIED", "transfer_unavailable", None if started else 0)
