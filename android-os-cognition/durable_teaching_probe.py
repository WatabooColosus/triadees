"""Measure actual native context transfer and retain synthetic evidence."""

import json
from pathlib import Path

from teaching_receipt import (
    CASES,
    LESSON,
    MODEL_SHA,
    build_receipt,
    canonical,
    persist,
    schedule,
    verify,
)

from triade.core.neuron_creator import NeuronCreator
from triade.core.neuron_registry import NeuronRegistry
from triade.core.neuron_trainer import NeuronTrainer


def measure(cache, transport):
    root = Path(cache) / "h13-teaching-evidence"
    root.mkdir(mode=0o700, exist_ok=False)
    registry = NeuronRegistry(db_path=root / "formation.sqlite3")
    spec = NeuronCreator().create(
        name="neurona_transferencia_persistente_lab",
        mission="Evaluar aprendizaje repetible mediante casos nuevos y evidencias verificables.",
        domain="learning",
        triggers=["verified_lesson"],
        inputs_allowed=["lesson", "held_out_case"],
        outputs_allowed=["classification", "evaluation"],
        success_metrics=["held_out_accuracy", "no_regression"],
        evidence_required=[
            "native_generation",
            "baseline",
            "candidate",
            "receipt_sha256",
        ],
    )
    assessment = NeuronTrainer().evaluate(spec)
    spec.status = "candidate"
    ident = registry.create_if_missing(spec)
    registry.store_training(ident, assessment)
    lesson_path = root / "lesson.json"
    lesson_path.write_bytes(canonical(LESSON))
    lesson = json.loads(lesson_path.read_text(encoding="utf-8"))
    questions = {case[0]: case[1] for case in CASES}
    observations = []
    before = int(transport.getCalls())
    for case, condition in schedule():
        system = "Responde solo NORI, VEK o DESCONOCIDO si no sabes."
        if condition == "candidate":
            system += " " + lesson
        result = json.loads(str(transport.generate(system, questions[case], 16)))
        if (
            result.get("status") != "PASS"
            or result.get("model_sha256") != MODEL_SHA
            or type(result.get("generated_tokens")) is not int
            or result["generated_tokens"] < 1
        ):
            raise RuntimeError("Native inference evidence unavailable")
        observations.append(
            {"case": case, "condition": condition, "actual": result["response"]}
        )
    calls = int(transport.getCalls()) - before
    if calls != len(schedule()):
        raise RuntimeError("Unexpected native call count")
    receipt = build_receipt(ident, observations)
    path = root / "receipt.json"
    sha = persist(path, receipt)
    verified = verify(path, expected_sha=sha, candidate_id=ident)
    reopened = NeuronRegistry(db_path=root / "formation.sqlite3")
    row = reopened.get_neuron(spec.name)
    # store_training persists the structural assessment status on the neuron.
    # Only non-operational candidate states may survive this isolated lab.
    training = reopened.list_training(ident)
    if (
        assessment.status not in {"candidate", "experimental_candidate"}
        or row is None
        or row["id"] != ident
        or row["status"] != assessment.status
        or len(training) != 1
        or training[0]["neuron_id"] != ident
        or training[0]["status"] != assessment.status
        or training[0]["training_data"] != assessment.to_dict()
    ):
        raise RuntimeError("Candidate identity or assessment evidence changed")
    return json.dumps(
        {
            "status": "MEASURED",
            "candidate_id": ident,
            "candidate_status": row["status"],
            "receipt_sha256": sha,
            "native_calls": calls,
            "baseline_correct": verified["baseline_correct"],
            "candidate_correct": verified["candidate_correct"],
            "controls_pass": verified["controls_pass"],
            "decision": verified["decision"],
            "production_activated": False,
            "weights_changed": False,
            "competence_certified": False,
        }
    )
