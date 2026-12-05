"""Measure context-based transfer on native Qwen; no model weight updates.

Synthetic rules and held-out tasks, no private data or production promotion.
A completed experiment is not necessarily an improvement.
"""

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from triade.core.neuron_creator import NeuronCreator
from triade.core.neuron_registry import NeuronRegistry
from triade.core.neuron_trainer import NeuronTrainer
from triade.models.android_native_provider import MODEL, AndroidNativeProvider

# Fictional inventory policy, independent of the held-out examples.
LESSON = (
    "En el inventario ficticio de Luma, una pieza con sello cobre va al "
    "estante NORI; una pieza con sello plata va al estante VEK."
)
CASES = (
    ("Una caja lleva sello cobre. ¿A qué estante va?", "NORI"),
    ("¿Dónde se guarda una esfera marcada con plata?", "VEK"),
    ("Llegó un cilindro con sello plata. Indica su destino.", "VEK"),
    ("Destino de una pieza triangular con sello cobre.", "NORI"),
)


def measure(cache, transport):
    with TemporaryDirectory(prefix="teaching-lab-", dir=cache) as folder:
        registry = NeuronRegistry(db_path=Path(folder) / "formation.sqlite3")
        spec = NeuronCreator().create(
            name="neurona_transferencia_conceptual_lab",
            mission="Evaluar transferencia repetible de reglas a casos nuevos.",
            domain="learning",
            triggers=["verified_lesson"],
            inputs_allowed=["lesson", "held_out_case"],
            outputs_allowed=["classification", "evaluation"],
            success_metrics=["held_out_accuracy", "no_regression"],
            evidence_required=["native_generation", "baseline", "candidate"],
        )
        assessment = NeuronTrainer().evaluate(spec)
        spec.status = "candidate"
        ident = registry.create_if_missing(spec)
        registry.store_training(ident, assessment)
        # Read the lesson back from a separate durable artifact. It contains no
        # held-out questions and is only available to the candidate condition.
        lesson_path = Path(folder) / "lesson.json"
        lesson_path.write_text(json.dumps({"lesson": LESSON}), encoding="utf-8")
        lesson = json.loads(lesson_path.read_text(encoding="utf-8"))["lesson"]
        provider = AndroidNativeProvider(
            lambda system, prompt, limit: str(transport.generate(system, prompt, limit))
        )
        before = int(transport.getCalls())
        observations = []
        for question, expected in CASES:
            row = {"expected": expected, "question": question}
            for condition, context in (("baseline", ""), ("candidate", lesson)):
                output = provider.generate(
                    MODEL,
                    question,
                    system=(
                        "Responde solo NORI, VEK o DESCONOCIDO si no sabes. "
                        + context
                    ),
                    options={"num_predict": 16},
                )
                if not output.ok:
                    return json.dumps({"status": "BLOCKED", "reason": output.error})
                value = re.sub(r"[^A-Z]", "", output.text.upper())
                row[condition] = {
                    "actual": output.text,
                    "correct": value == expected,
                    "tokens": output.eval_count,
                    "duration_ns": output.total_duration,
                }
            observations.append(row)
        baseline = sum(row["baseline"]["correct"] for row in observations)
        candidate = sum(row["candidate"]["correct"] for row in observations)
        regression = any(
            row["baseline"]["correct"] and not row["candidate"]["correct"]
            for row in observations
        )
        decision = (
            "regressed"
            if regression
            else ("improved" if candidate > baseline else "neutral")
        )
        report = {
            "status": "MEASURED",
            "scope": "synthetic_native_context_transfer",
            "candidate_id": ident,
            "specification_score": assessment.score,
            "baseline_correct": baseline,
            "candidate_correct": candidate,
            "cases": observations,
            "native_calls": int(transport.getCalls()) - before,
            "decision": decision,
            "production_activated": False,
            "weights_changed": False,
            "competence_certified": False,
        }
        return json.dumps(report, ensure_ascii=False)
