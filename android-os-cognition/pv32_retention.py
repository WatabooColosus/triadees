"""PV32.8: read-only retention measurement, never a competence promotion."""

import json
import os
import sys
from hashlib import sha256
from pathlib import Path

from echo_evaluation import HELD_OUT
from pv31_independent_review import digest
from pv31_integral_review import _load
from pv31_transfer_evaluation import CASES
from pv32_adaptive_formation import EXAMPLES
from pv32_candidate_memory import recover
from pv32_recoverable_procedure import apply, serialize

# Fixed labels are specified before execution, not derived from the detector.
CASES_NEW = (
    ("ret-01", "¿Cuántas horas faltan?", "cuantas horas faltan", True),
    ("ret-02", "Abre el catálogo", "ABRE EL CATALOGO!", True),
    ("ret-03", "Puerto: 8080", "puerto 8080", True),
    ("ret-04", "Módulo azul", "modulo   azul", True),
    ("ret-05", "Café recién hecho", "cafe recien hecho.", True),
    ("ret-06", "Año nuevo", "ano nuevo", True),
    ("ret-07", "Red-local", "red local", True),
    ("ret-08", "¿Listo para iniciar?", "listo para iniciar", True),
    ("ret-09", "Puerta abierta", "Puerta cerrada", False),
    ("ret-10", "Volumen 12", "volumen 21", False),
    ("ret-11", "Sin conexión", "Con conexión", False),
    ("ret-12", "Revisa el disco duro", "Revisa el disco", False),
    ("ret-13", "Agua fría", "Agua fría disponible", False),
    ("ret-14", "Redlocal", "red local", False),
    ("ret-15", "Primero después", "Después primero", False),
    ("ret-16", "Consulta el reloj", "Son las tres", False),
)


def manifest():
    previous = {(q, a) for _, q, a, _ in (*HELD_OUT, *CASES)}
    previous.update((q, a) for q, a, _ in EXAMPLES)
    if any((q, a) in previous for _, q, a, _ in CASES_NEW):
        raise ValueError("retention case overlap")
    return digest(CASES_NEW)


def _db_hash(directory):
    path = Path(directory) / "pv32-candidates.sqlite3"
    if path.is_symlink() or path.stat().st_size > 16777216:
        raise ValueError("invalid retention database")
    return sha256(path.read_bytes()).hexdigest()


def measure(directory, candidate_id):
    before = _db_hash(directory)
    record, curriculum, transfer = recover(directory, candidate_id)
    raw = serialize(record["procedure"])
    rows = []
    for case_id, question, answer, _ in CASES_NEW:
        observed = apply(
            curriculum, transfer, record["source_commit_claimed"], raw, question, answer
        )
        rows.append({"case_id": case_id, "observation": observed})
    if _db_hash(directory) != before:
        raise ValueError("retention changed the candidate database")
    result = {
        "scope": "pv32_host_retention_measurement",
        "candidate_id": candidate_id,
        "procedure_sha256": record["procedure"]["procedure_sha256"],
        "manifest_sha256": manifest(),
        "database_sha256": before,
        "pid": os.getpid(),
        "rows": rows,
        "model_calls": 0,
        "learning_demonstrated": False,
        "production": False,
        "promotion_allowed": False,
    }
    return {**result, "measurement_sha256": digest(result)}


def _score(measurement):
    body = dict(measurement)
    claimed = body.pop("measurement_sha256")
    if (
        claimed != digest(body)
        or body["scope"] != "pv32_host_retention_measurement"
        or body["manifest_sha256"] != manifest()
        or body["model_calls"] != 0
        or body["learning_demonstrated"] is not False
        or body["production"] is not False
        or body["promotion_allowed"] is not False
        or len(body["rows"]) != len(CASES_NEW)
    ):
        raise ValueError("retention measurement identity mismatch")
    results = []
    for case, row in zip(CASES_NEW, body["rows"], strict=True):
        case_id, question, answer, expected = case
        observation = dict(row["observation"])
        observed_digest = observation.pop("observation_sha256")
        nested = dict(observation["case_observation"])
        nested_digest = nested.pop("observation_sha256")
        if (
            row["case_id"] != case_id
            or observed_digest != digest(observation)
            or nested_digest != digest(nested)
            or nested["input_sha256"] != digest([question, answer])
            or observation["procedure_sha256"] != body["procedure_sha256"]
            or observation["model_calls"] != 0
            or nested["model_calls"] != 0
            or type(nested["observed"]) is not bool
            or any(
                packet.get(flag) is not False
                for packet in (observation, nested)
                for flag in (
                    "execution_authorized",
                    "learning_admitted",
                    "production",
                    "promotion_allowed",
                )
            )
        ):
            raise ValueError("retention case evidence mismatch")
        results.append(nested["observed"] is expected)
    return results


def verify(first, second):
    left, right = _score(first), _score(second)
    if (
        any(
            first[key] != second[key]
            for key in ("candidate_id", "procedure_sha256", "database_sha256", "rows")
        )
        or first["pid"] == second["pid"]
    ):
        raise ValueError("independent process retention mismatch")
    return {
        "scope": "pv32_host_retention_review",
        "status": "evidence_consistent",
        "correct": sum(right),
        "total": len(CASES_NEW),
        "accuracy": sum(right) / len(CASES_NEW),
        "regressions": sum(a and not b for a, b in zip(left, right, strict=True)),
        "rubric_passed": all(right),
        "candidate_id": first["candidate_id"],
        "first_measurement_sha256": first["measurement_sha256"],
        "second_measurement_sha256": second["measurement_sha256"],
        "distinct_pid_reported": True,
        "independent_process_attested": False,
        "model_calls": 0,
        "physical_device_verified": False,
        "learning_demonstrated": False,
        "production": False,
        "promotion_allowed": False,
    }


if __name__ == "__main__":
    if sys.argv[1] == "measure":
        result = measure(sys.argv[2], _load(sys.argv[3])["candidate_id"])
    elif sys.argv[1] == "verify":
        result = verify(_load(sys.argv[2]), _load(sys.argv[3]))
    else:
        raise ValueError("unknown retention operation")
    print(json.dumps(result, sort_keys=True, allow_nan=False))
