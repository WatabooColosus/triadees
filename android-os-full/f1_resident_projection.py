"""Re-express the measured corpus as local relations, never a final verdict."""

import json
import sys
from pathlib import Path

from f1_resident_corpus_review import digest, validate

SOURCE_SHA = "5d34997f25aaa8d8679fee0c9ab58b2697357df673d5146e5f7289f25723fb41"


def relations(facts):
    return {
        "tarea_terminada": facts["estado_tarea"] == "completed",
        "recibos_coinciden": facts["recibo_solicitado"] == facts["recibo_registrado"],
        "generaciones_coinciden": (
            facts["generacion_manifiesto"] == facts["generacion_registrada"]
        ),
        "hashes_log_coinciden": (
            facts["hash_log_actual"] == facts["hash_log_registrado"]
        ),
        "referencias_coinciden": (
            facts["referencia_real"] == facts["referencia_registrada"]
        ),
        "integridad_sqlite": facts["quick_check"] == "ok",
        "claves_foraneas_integras": facts["foreign_keys_ok"] is True,
    }


def project(source):
    validate(source)
    if source["contract_sha256"] != SOURCE_SHA:
        raise ValueError("unexpected original corpus")
    body = {
        key: value
        for key, value in source.items()
        if key not in ("status", "contract_sha256", "cases", "steps")
    }
    cases = []
    for case in source["cases"]:
        facts = relations(case["facts"])
        # Only validate the isolated experimental projection against the
        # independently generated label. Never send the aggregate to inference.
        if all(facts.values()) is not case["expected"]:
            raise ValueError("projection changed the reference")
        cases.append({**case, "facts": facts})
    by_id = {case["case_id"]: case for case in cases}
    steps = [
        {
            **step,
            "prompt": json.dumps(by_id[step["case_id"]]["facts"], sort_keys=True),
        }
        for step in source["steps"]
    ]
    body.update(
        cases=cases,
        steps=steps,
        parent_contract_sha256=SOURCE_SHA,
        representation="explicit_local_relations",
        repeated_cases=True,
        final_verdict_in_prompt=False,
    )
    return validate({**body, "status": "PASS", "contract_sha256": digest(body)})


if __name__ == "__main__":
    source, output = map(Path, sys.argv[1:])
    if source.stat().st_size > 1048576:
        raise ValueError("corpus size")
    result = project(json.loads(source.read_text()))
    output.write_text(json.dumps(result, sort_keys=True))
    print(result["contract_sha256"])
