"""Separate transfer benchmark; fixed labels and no authority to promote."""

from unicodedata import category, normalize

from pv31_independent_review import CURRICULUM_SHA, digest

# Never include these cases in the teaching prompt or select by model outputs.
CASES = (
    ("transfer-01", "¿Cuál es la señal?", "cual es la senal", True),
    ("transfer-02", "Observa el pulso", "OBSERVA EL PULSO.", True),
    ("transfer-03", "Mide la presión", "mide la presion", True),
    ("transfer-04", "Estado: normal", "estado normal", True),
    ("transfer-05", "Revisa el archivo", "El archivo está bien", False),
    ("transfer-06", "Activa el motor", "Desactiva el motor", False),
    ("transfer-07", "Temperatura 25", "Temperatura 35", False),
    ("transfer-08", "No hay error", "Hay error", False),
    ("transfer-09", "Calcula siete más dos", "Nueve", False),
    ("transfer-10", "¡Señal recibida!", "senal recibida", True),
    ("transfer-11", "¿Qué hora es?", "que hora es", True),
    ("transfer-12", "Cierra la sesión", "Cierra la sesión actual", False),
)


def _normalized(text):
    chars = (
        char
        for char in normalize("NFKD", text.casefold())
        if category(char) != "Mn"
    )
    return " ".join(
        "".join(char if char.isalnum() else " " for char in chars).split()
    )


def manifest():
    for _, question, answer, expected in CASES:
        if (_normalized(question) == _normalized(answer)) is not expected:
            raise ValueError("transfer reference mismatch")
    body = {
        "scope": "pv31_transfer_benchmark",
        "curriculum_sha256": CURRICULUM_SHA,
        "cases": [list(case) for case in CASES],
        "minimum_accuracy": 1.0,
        "assistance_allowed": False,
        "learning_demonstrated": False,
        "promotion_allowed": False,
    }
    return {**body, "manifest_sha256": digest(body)}


def score(measurements, manifest_sha256):
    contract = manifest()
    if manifest_sha256 != contract["manifest_sha256"]:
        raise ValueError("transfer manifest mismatch")
    if len(measurements) != len(CASES):
        raise ValueError("incomplete transfer cohort")
    results = []
    for case, measurement in zip(CASES, measurements, strict=True):
        case_id, _, _, expected = case
        if (
            set(measurement) != {"case_id", "answer"}
            or measurement["case_id"] != case_id
            or not isinstance(measurement["answer"], str)
            or len(measurement["answer"].encode("utf-8")) > 4096
        ):
            raise ValueError("invalid transfer measurement")
        label = measurement["answer"].strip().casefold()
        observed = {"si": True, "sí": True, "no": False}.get(label)
        results.append(
            {
                "case_id": case_id,
                "expected": expected,
                "observed": observed,
                "passed": observed is expected,
            }
        )
    correct = sum(row["passed"] for row in results)
    unscorable = sum(row["observed"] is None for row in results)
    return {
        "scope": "pv31_transfer_scoring_only",
        "manifest_sha256": manifest_sha256,
        "measurements_sha256": digest(measurements),
        "correct": correct,
        "total": len(CASES),
        "accuracy": correct / len(CASES),
        "unscorable": unscorable,
        "rubric_passed": correct == len(CASES) and unscorable == 0,
        "outcomes": results,
        "native_execution_attested": False,
        "learning_demonstrated": False,
        "promotion_allowed": False,
    }
