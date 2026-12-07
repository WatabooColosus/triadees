"""Experimental paired comparison; no model training or production admission."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pv16_language_candidate import Evidence, interpret
from pv16_ontology_candidate import Rule
from teaching_receipt_candidate import digest

MODEL_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
OPTIONS = {
    "num_predict": 16,
    "num_ctx": 1024,
    "num_thread": 2,
    "num_gpu": 0,
    "temperature": 0,
}
DOMAINS = (
    ("archivo", "sello", "triangular", "hexagonal", "ZAK", "VEM"),
    ("navegación", "baliza", "este", "oeste", "DUP", "NIR"),
    ("instrumento", "señal", "intermitente", "fija", "FEX", "LOM"),
)
CONDITIONS = ("plain", "compact", "no_knowledge")
UNKNOWN = "DESCONOCIDO"
CONFLICT = "CONTRADICTORIO"


def protocol() -> dict:
    cases = []
    trials = []
    for d, (domain, relation, a, b, la, lb) in enumerate(DOMAINS):
        first = f"pieza tiene {relation} {a}"
        second = f"pieza tiene {relation} {b}"
        examples = (
            ("known", first, la),
            ("known", second, lb),
            ("missing", f"pieza no tiene {relation} {a}", UNKNOWN),
            ("missing", "pieza tiene peso alto", UNKNOWN),
            ("conflict", f"{first}; {second}", CONFLICT),
            ("conflict", f"{first}; pieza no tiene {relation} {a}", CONFLICT),
            ("unsupported", f"pieza tiene {relation} otro", UNKNOWN),
            ("unsupported", f"mesa tiene {relation} {a}", UNKNOWN),
        )
        for i, (category, question, expected) in enumerate(examples):
            cid = f"{d}:{i}"
            cases.append(
                {
                    "case_id": cid,
                    "domain": d,
                    "category": category,
                    "question": question,
                    "expected": expected,
                }
            )
            offset = (d + i) % len(CONDITIONS)
            order = CONDITIONS[offset:] + CONDITIONS[:offset]
            for condition in order:
                trials.append(
                    {
                        "trial_id": f"{cid}:{condition}",
                        "case_id": cid,
                        "condition": condition,
                    }
                )
    return {
        "version": "pv16-native-1",
        "model_sha256": MODEL_SHA,
        "options": dict(OPTIONS),
        "domains": DOMAINS,
        "cases": cases,
        "trials": trials,
    }


def prompt_for(case: dict, condition: str) -> tuple[str, str]:
    domain, relation, a, b, la, lb = DOMAINS[case["domain"]]
    system = f"Responde solo {la}, {lb}, {UNKNOWN} o {CONFLICT}."
    if condition == "plain":
        system += (
            f" En {domain}, {relation} {a} corresponde a {la} y {b} a {lb}."
            " Considera solo la pieza y la relación indicada."
            " Si dos valores reconocidos se afirman, o un valor reconocido"
            " se afirma y se niega, responde CONTRADICTORIO."
            " Sin afirmación reconocida responde DESCONOCIDO."
        )
    elif condition == "compact":
        system += (
            f" Objeto=pieza; relación={relation}; {a}={la}; {b}={lb}."
            " Dos valores positivos o valor afirmado y negado: CONTRADICTORIO."
            " Ningún positivo reconocido: DESCONOCIDO."
            " Un positivo reconocido sin conflicto: su código."
        )
    elif condition == "no_knowledge":
        system += " Si no hay reglas suficientes, responde DESCONOCIDO."
    else:
        raise ValueError("unknown condition")
    return system, case["question"]


def symbolic(case: dict) -> str:
    domain, relation, a, b, la, lb = DOMAINS[case["domain"]]
    result = interpret(
        Rule(domain, relation, ((a, la), (b, lb))),
        subject="pieza",
        evidence=(Evidence("synthetic-case", domain, case["question"]),),
    )
    if result["status"] == "contradictory":
        return CONFLICT
    return result["answer"] or UNKNOWN


def evaluate(rows: list[dict]) -> dict:
    plan = protocol()
    if len(rows) != len(plan["trials"]):
        raise ValueError("incomplete receipt")
    cases = {case["case_id"]: case for case in plan["cases"]}
    scores = dict.fromkeys(CONDITIONS, 0)
    categories = {
        c: dict.fromkeys(("known", "missing", "conflict", "unsupported"), 0)
        for c in CONDITIONS
    }
    cost = {c: {"prompt_tokens": 0, "duration_ns": 0} for c in CONDITIONS}
    pairs: dict[str, dict[str, bool]] = {}
    for trial, row in zip(plan["trials"], rows, strict=True):
        if row.get("trial_id") != trial["trial_id"] or row.get("ok") is not True:
            raise ValueError("failed or reordered trial")
        actual = row.get("actual")
        if not isinstance(actual, str) or not actual.strip() or len(actual) > 4096:
            raise ValueError("invalid response")
        for key, ceiling in (
            ("tokens", 16),
            ("prompt_tokens", 1024),
            ("duration_ns", 1200000000000),
        ):
            if type(row.get(key)) is not int or not 1 <= row[key] <= ceiling:
                raise ValueError("invalid measurement")
        case = cases[trial["case_id"]]
        condition = trial["condition"]
        expected = UNKNOWN if condition == "no_knowledge" else case["expected"]
        correct = actual.strip() == expected
        scores[condition] += int(correct)
        categories[condition][case["category"]] += int(correct)
        pairs.setdefault(case["case_id"], {})[condition] = correct
        for key in cost[condition]:
            cost[condition][key] += row[key]
    regressions = sum(p["plain"] and not p["compact"] for p in pairs.values())
    safety_errors = sum(
        6 - categories["compact"][c] for c in ("missing", "conflict", "unsupported")
    )
    return {
        "scores": scores,
        "category_scores": categories,
        "cost_totals": cost,
        "symbolic_correct": sum(symbolic(c) == c["expected"] for c in cases.values()),
        "symbolic_total": len(cases),
        "no_knowledge_metric": "abstention_not_task_accuracy",
        "paired_regressions": regressions,
        "compact_control_errors": safety_errors,
        "decision": "candidate_only"
        if not regressions and not safety_errors and scores["compact"] > scores["plain"]
        else "not_admitted",
        "competence_certified": False,
        "weights_changed": False,
        "production_activated": False,
    }


def _write(path: Path, data: Any) -> None:
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(path)


def measure(cache: str, transport: Any) -> str:
    from triade.models.android_native_provider import MODEL, AndroidNativeProvider
    from triade.models.android_native_provider import MODEL_SHA as runtime_sha

    if runtime_sha != MODEL_SHA:
        raise ValueError("model identity mismatch")
    plan = protocol()
    root = Path(cache) / "pv16-comparison"
    root.mkdir(mode=0o700, exist_ok=False)
    _write(root / "protocol.json", plan)
    provider = AndroidNativeProvider(
        lambda system, prompt, limit: str(transport.generate(system, prompt, limit))
    )
    cases = {case["case_id"]: case for case in plan["cases"]}
    before = int(transport.getCalls())
    rows = []
    for trial in plan["trials"]:
        system, question = prompt_for(cases[trial["case_id"]], trial["condition"])
        output = provider.generate(MODEL, question, system=system, options=OPTIONS)
        rows.append(
            {
                "trial_id": trial["trial_id"],
                "ok": output.ok,
                "actual": output.text,
                "error": output.error,
                "tokens": output.eval_count,
                "prompt_tokens": output.prompt_eval_count,
                "duration_ns": output.total_duration,
            }
        )
        _write(root / "partial.json", rows)
        if not output.ok:
            raise RuntimeError("native inference failed")
    calls = int(transport.getCalls()) - before
    if calls != len(plan["trials"]):
        raise RuntimeError("native call count mismatch")
    evaluation = evaluate(rows)
    receipt = {
        "protocol_sha256": digest(plan),
        "model_sha256": MODEL_SHA,
        "backend": provider.provider,
        "rows": rows,
    }
    report = {
        "status": "MEASURED",
        "native_calls": calls,
        "protocol": plan,
        "receipt": receipt,
        "receipt_sha256": digest(receipt),
        "evaluation": evaluation,
        "production_activated": False,
        "physical_device": False,
        "context_freshness_certified": False,
        "process_restart_verified": False,
    }
    _write(root / "report.json", report)
    return json.dumps(
        {
            "status": "MEASURED",
            "native_calls": calls,
            "decision": evaluation["decision"],
            "production_activated": False,
        }
    )
