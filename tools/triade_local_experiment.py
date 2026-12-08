"""Explicit local laboratory; prints evidence without updating learning tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from triade.core.resource_probe import build_resource_probe
from triade.models.ollama_client import OllamaClient
from triade.neurons.context_efficiency import compare_contexts
from triade.neurons.experiment_evidence_store import ExperimentEvidenceStore
from triade.neurons.lesson_transfer import load_prepared_lesson
from triade.neurons.local_experiment import MAX_LESSON_CHARS, run_prompt_experiment


def _admit_comparison() -> bool:
    sample = build_resource_probe()
    available = sample.get("memory", {}).get("available_gb")
    power = sample.get("power", {})
    battery = power.get("battery_percent")
    thermal = sample.get("thermal", {}).get("thermal_status")
    return (
        isinstance(available, (int, float))
        and available >= 1.5
        and thermal not in {"high", "critical"}
        and (battery is None or power.get("ac_connected") is True or battery >= 25)
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain")
    parser.add_argument("--model", required=True)
    material = parser.add_mutually_exclusive_group(required=True)
    material.add_argument("--lesson-file", type=Path)
    material.add_argument("--session")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--record", action="store_true")
    parser.add_argument(
        "--context-budget", type=int, help="Experimental character limit"
    )
    parser.add_argument("--compare-contexts", action="store_true")
    args = parser.parse_args()
    if args.compare_contexts and (
        not args.session or args.context_budget is None or args.record
    ):
        parser.error(
            "comparison requires --session and --context-budget, without --record"
        )
    if not args.db.is_file():
        parser.error("existing local coordination database required")
    prepared = None
    if args.session:
        prepared = load_prepared_lesson(
            args.db, args.session, context_budget=args.context_budget
        )
        if args.domain and args.domain != prepared["domain"]:
            parser.error("domain differs from prepared session")
        args.domain = prepared["domain"]
        lesson = prepared["lesson"]
    else:
        if args.context_budget is not None:
            parser.error("--context-budget requires --session")
        if not args.domain:
            parser.error("--domain required for a standalone lesson file")
        with args.lesson_file.open(encoding="utf-8") as source:
            lesson = source.read(MAX_LESSON_CHARS + 1)
    if not lesson.strip() or len(lesson) > MAX_LESSON_CHARS:
        parser.error("lesson must contain 1 to 4000 characters")
    client = OllamaClient(
        base_url="http://127.0.0.1:11434", db_path=args.db, timeout=60
    )
    if args.compare_contexts:
        full = load_prepared_lesson(args.db, args.session)
        if (
            prepared is None
            or full["lesson_sha256"]
            != prepared["context_projection"]["original_lesson_sha256"]
            or full["candidate_ids"] != prepared["candidate_ids"]
            or full["source_refs"] != prepared["source_refs"]
            or full["domain"] != prepared["domain"]
        ):
            parser.error("prepared lesson changed during comparison setup")
        report = compare_contexts(
            client,
            domain=args.domain,
            model=args.model,
            full=full["lesson"],
            compact=lesson,
            admit=_admit_comparison,
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["status"] == "completed" else 1
    report = run_prompt_experiment(
        client, domain=args.domain, model=args.model, lesson=lesson
    )
    if prepared is not None:
        report["educator_session"] = {
            key: value for key, value in prepared.items() if key != "lesson"
        }
    if args.record and report["status"] == "completed":
        receipt = ExperimentEvidenceStore(args.db).record(report)
        print(
            json.dumps(
                {"receipt": receipt, "report": report}, ensure_ascii=False, indent=2
            )
        )
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
