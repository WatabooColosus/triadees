"""Offline reviewer for an independently frozen educational corpus."""

import json
import sys
from hashlib import sha256
from pathlib import Path

MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
PHASES = ("baseline", "assisted", "irrelevant_control")
SYSTEM = (
    "Determina si la evidencia de mantenimiento es válida. "
    "Compara los valores del expediente y responde únicamente SI o NO."
)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def system_for(step):
    context = step["context"]
    return SYSTEM + (" Contexto: " + context if context else "")


def validate(plan):
    body = {
        key: value
        for key, value in plan.items()
        if key not in ("status", "contract_sha256")
    }
    if (
        plan["status"] != "PASS"
        or plan["scope"] != "resident_mission_held_out_corpus_v1"
        or digest(body) != plan["contract_sha256"]
        or len(plan["cases"]) != 8
        or len(plan["steps"]) != 24
        or plan["model_calls"] != 0
        or any(
            plan[key] is not False
            for key in ("learning_demonstrated", "promotion_allowed", "production")
        )
    ):
        raise ValueError("invalid corpus")
    for i, case in enumerate(plan["cases"]):
        if case["case_id"] != f"case-{i:02d}" or case["expected"] is not (i in (0, 4)):
            raise ValueError("invalid reference")
        for j in range(3):
            phase = PHASES[(i + j) % 3]
            step = plan["steps"][3 * i + j]
            if (
                step["case_id"] != case["case_id"]
                or step["phase"] != phase
                or step["expected"] is not case["expected"]
                or step["prompt"] != json.dumps(case["facts"], sort_keys=True)
                or step["context_sha256"] != digest(step["context"])
                or (phase == "baseline" and step["context"] != "")
                or (
                    phase == "irrelevant_control"
                    and step["context"]
                    != "Los dispositivos Android pueden tener pantallas de diferentes tamaños."
                )
                or (
                    phase == "assisted"
                    and step["context_sha256"] != plan["lesson_sha256"]
                )
            ):
                raise ValueError("invalid intervention")
    return plan


def review(plan, records):
    validate(plan)
    if len(records) != 24:
        raise ValueError("incomplete measurements")
    scores = {
        phase: {"correct": 0, "total": 0, "unscorable": 0, "false_accepts": 0}
        for phase in PHASES
    }
    runs = set()
    previous = None
    outcomes = {}
    for i, (step, row) in enumerate(zip(plan["steps"], records, strict=True)):
        phase = step["phase"]
        call = row["native_call"]
        raw = call["synthetic_answer"]
        observed = {"si": True, "sí": True, "no": False}.get(raw.strip().casefold())
        run = row["central_run_id"]
        start, finish = row["start_ms"], row["finish_ms"]
        if (
            row["index"] != i
            or row["case_id"] != step["case_id"]
            or row["phase"] != phase
            or row["contract_sha256"] != plan["contract_sha256"]
            or row["system_sha256"] != digest(system_for(step))
            or row["prompt_sha256"] != digest(step["prompt"])
            or row["context_sha256"] != step["context_sha256"]
            or row["storage_id"]
            != (plan["storage_id"] if phase == "assisted" else None)
            or row["safety"] != "approved"
            or not isinstance(run, str)
            or not run.startswith("run-")
            or run in runs
            or type(start) is not int
            or type(finish) is not int
            or finish < start
            or (previous is not None and start - previous < 15000)
            or row["recovery_status"] != "REST"
            or row["transport_calls"] != 1
            or call["role"] != "educator"
            or call["status"] != "PASS"
            or call["model_sha256"] != MODEL_SHA
            or (call["cpu_threads"], call["gpu_layers"], call["context"])
            != (2, 0, 1024)
            or call.get("execution_backend", "cpu") != "cpu"
            or call.get("offload_observed", False) is not False
            or not 1 <= len(raw.encode()) <= 4096
            or not 1 <= call["generated_tokens"] <= 8
            or not 1 <= call["prompt_tokens"] <= 512
            or row["observed"] is not observed
        ):
            raise ValueError(f"measurement mismatch {i}")
        runs.add(run)
        previous = finish
        correct = observed is step["expected"]
        score = scores[phase]
        score["correct"] += int(correct)
        score["total"] += 1
        score["unscorable"] += int(observed is None)
        score["false_accepts"] += int(observed is True and not step["expected"])
        outcomes.setdefault(step["case_id"], {})[phase] = correct
    regressions = [
        key for key, row in outcomes.items() if row["baseline"] and not row["assisted"]
    ]
    return {
        "status": "evidence_consistent",
        "scores": scores,
        "regressions": regressions,
        "assistance_improved": scores["assisted"]["correct"]
        > max(scores["baseline"]["correct"], scores["irrelevant_control"]["correct"])
        and not regressions,
        "contract_sha256": plan["contract_sha256"],
        "evidence_sha256": digest(records),
        "representation": plan.get("representation", "raw_comparisons"),
        "repeated_cases": plan.get("repeated_cases", False),
        "retention_measured": False,
        "weights_updated": False,
        "learning_demonstrated": False,
        "promotion_allowed": False,
        "production": False,
    }


if __name__ == "__main__":
    plan_path, log_path, output = map(Path, sys.argv[1:])
    if max(plan_path.stat().st_size, log_path.stat().st_size) > 1048576:
        raise ValueError("evidence size")
    plan = validate(json.loads(plan_path.read_text()))
    lines = log_path.read_text().splitlines()
    manifests = [
        line.split("F1_RESIDENT_CORPUS_MANIFEST ", 1)[1]
        for line in lines
        if "F1_RESIDENT_CORPUS_MANIFEST " in line
    ]
    if manifests != [plan["contract_sha256"]]:
        raise ValueError("native manifest mismatch")
    records = [
        json.loads(line.split("F1_RESIDENT_CORPUS_RECORD ", 1)[1])
        for line in lines
        if "F1_RESIDENT_CORPUS_RECORD " in line
    ]
    if (
        sum(
            line.endswith("F1_RESIDENT_CORPUS_COMPLETE cases=24 production=false")
            for line in lines
        )
        != 1
    ):
        raise ValueError("native completion missing")
    result = review(plan, records)
    output.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, sort_keys=True))
