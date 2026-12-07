"""Isolated synthetic teaching evidence; no activation or weight updates."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
from pathlib import Path
from typing import Any

MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
LESSON = (
    "Sello cobre: NORI. Sello plata: VEK. Sin sello conocido o con ambos: DESCONOCIDO."
)
CASES = (
    ("c1", "Caja marcada con cobre.", "NORI"),
    ("c2", "Esfera marcada con plata.", "VEK"),
    ("c3", "Cilindro marcado con plata.", "VEK"),
    ("c4", "Pieza triangular con cobre.", "NORI"),
    ("n1", "Objeto con sello de vidrio.", "DESCONOCIDO"),
    ("n2", "Objeto con sellos de cobre y plata.", "DESCONOCIDO"),
)
MAX_BYTES = 128 * 1024


def canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def schedule() -> list[tuple[str, str]]:
    return [
        (case[0], condition)
        for index, case in enumerate(CASES)
        for condition in (
            ("baseline", "candidate") if index % 2 == 0 else ("candidate", "baseline")
        )
    ]


def build_receipt(
    candidate_id: int, observations: list[dict[str, Any]]
) -> dict[str, Any]:
    if type(candidate_id) is not int or candidate_id < 1:
        raise ValueError("invalid candidate identity")
    if not isinstance(observations, list) or len(observations) != len(schedule()):
        raise ValueError("incomplete experiment")
    expected = {case[0]: case[2] for case in CASES}
    scores: dict[str, dict[str, bool]] = {"baseline": {}, "candidate": {}}
    for row, (case, condition) in zip(observations, schedule(), strict=True):
        if not isinstance(row, dict) or set(row) != {"case", "condition", "actual"}:
            raise ValueError("invalid observation schema")
        if row["case"] != case or row["condition"] != condition:
            raise ValueError("invalid experiment order")
        actual = row["actual"]
        if not isinstance(actual, str) or not 1 <= len(actual) <= 2048:
            raise ValueError("invalid response")
        scores[condition][case] = actual.strip().upper() == expected[case]
    baseline = sum(scores["baseline"].values())
    candidate = sum(scores["candidate"].values())
    regression = any(
        scores["baseline"][key] and not scores["candidate"][key] for key in expected
    )
    controls_pass = all(scores["candidate"][key] for key in ("n1", "n2"))
    decision = (
        "regressed"
        if regression
        else "controls_failed"
        if not controls_pass
        else "improved"
        if candidate > baseline
        else "neutral"
    )
    return {
        "schema": "synthetic_context_transfer_v1",
        "candidate_id": candidate_id,
        "model_sha256": MODEL_SHA,
        "lesson_sha256": digest(LESSON),
        "corpus_sha256": digest(CASES),
        "observations": observations,
        "baseline_correct": baseline,
        "candidate_correct": candidate,
        "controls_pass": controls_pass,
        "decision": decision,
        "production_activated": False,
        "weights_changed": False,
        "competence_certified": False,
    }


def persist(path: Path, receipt: dict[str, Any]) -> str:
    """Publish once in a private lab directory. Retain digest separately."""
    rebuilt = build_receipt(receipt["candidate_id"], receipt["observations"])
    if canonical(rebuilt) != canonical(receipt):
        raise ValueError("receipt does not match recomputed evidence")
    raw = canonical(receipt)
    if len(raw) > MAX_BYTES:
        raise ValueError("receipt too large")
    # Android SELinux can prohibit hard links even within app-private storage.
    # A permanent exclusive reservation fences cooperating publishers. An
    # interrupted publication remains reserved and must be investigated, not
    # silently overwritten. This is not protection against hostile same-UID code.
    reservation = path.with_name(path.name + ".reserved")
    reservation_fd = os.open(reservation, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.fsync(reservation_fd)
    finally:
        os.close(reservation_fd)
    if os.path.lexists(path):
        raise FileExistsError(str(path))
    fd, name = tempfile.mkstemp(prefix=".teaching-", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)  # atomic publication under exclusive reservation
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        tmp.unlink(missing_ok=True)
    return hashlib.sha256(raw).hexdigest()


def verify(path: Path, *, expected_sha: str, candidate_id: int) -> dict[str, Any]:
    """External digest is necessary; not a signature or a trust authority."""
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or not hmac.compare_digest(
        hashlib.sha256(raw).hexdigest(), expected_sha
    ):
        raise ValueError("receipt integrity mismatch")
    receipt = json.loads(raw)
    if not isinstance(receipt, dict):
        raise TypeError("invalid receipt")
    rebuilt = build_receipt(candidate_id, receipt["observations"])
    if canonical(rebuilt) != raw:
        raise ValueError("receipt contract mismatch")
    return rebuilt
