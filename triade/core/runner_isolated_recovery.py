"""Read-only cross-check of a closed synthetic Runner cycle, never a learning grant."""

import json
from pathlib import Path

from triade.db import sqlite3

from .contracts import TriadicCycleTrace
from .triadic_cycle import _reference, verify_triadic_cycle_trace

FIELDS = {
    "input.json": "input",
    "signals.json": "signals",
    "memory.json": "memory_recalled",
    "crystal.json": "crystal_regulation",
    "plan.json": "central_proposal",
    "safety.json": "safety_decision",
    "output.json": "final_action",
}


def _read(path):
    if path.is_symlink() or path.stat().st_size > 1024 * 1024:
        raise ValueError("invalid recovery artifact")
    return json.loads(path.read_text(encoding="utf-8"))


def recover_isolated_cycle(db_path: Path, run_path: Path):
    """Compare archived payloads, required references and selected SQLite rows."""
    if not (run_path / "CLOSED").is_file():
        raise ValueError("cycle not closed")
    integrity = _read(run_path / "integrity.json")
    scope = integrity.get("scope")
    if (
        scope not in {"synthetic_rules_only", "synthetic_shared_inference"}
        or integrity.get("closed") is not True
        or integrity.get("production") is not False
    ):
        raise ValueError("not a closed synthetic cycle")
    trace = TriadicCycleTrace(**_read(run_path / "triadic_cycle_trace.json"))
    if trace.run_id != integrity.get("run_id") or trace.run_id != run_path.name:
        raise ValueError("run identity mismatch")
    payloads = {name: _read(run_path / name) for name in FIELDS}
    for name, field in FIELDS.items():
        if (
            payloads[name] != getattr(trace, field)
            or payloads[name].get("run_id") != trace.run_id
        ):
            raise ValueError("artifact mismatch: " + name)
    refs = {name: _reference(name, value) for name, value in payloads.items()}
    expected = {
        "hypothalamus": ["input", "signals"],
        "bodega": ["input", "memory"],
        "crystal": ["signals", "memory", "crystal"],
        "central": ["input", "signals", "memory", "crystal", "plan"],
        "safety": ["signals", "memory", "crystal", "plan", "safety"],
        "final_action": ["safety", "output"],
    }
    if trace.causal_references != {
        key: [refs[name + ".json"] for name in values]
        for key, values in expected.items()
    }:
        raise ValueError("incomplete causal references")
    checked = verify_triadic_cycle_trace(trace)
    if checked["status"] != "verified" or integrity.get("trace") != checked:
        raise ValueError("trace verification mismatch")
    if _read(run_path / "triadic_cycle_trace_verification.json") != checked:
        raise ValueError("stored verification mismatch")
    packet = payloads["input.json"]
    output = payloads["output.json"]
    report = _read(run_path / "report.json")
    diff = output["memory_diff"]
    if (
        packet["source"] != "synthetic_lab"
        or diff.get("scope") != scope
        or diff.get("learning_admitted") is not False
        or report.get("run_id") != trace.run_id
    ):
        raise ValueError("invalid synthetic cycle scope")
    with sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        run = conn.execute(
            "SELECT source,user_input,status,closed_at FROM runs WHERE run_id=?",
            (trace.run_id,),
        ).fetchone()
        episode = conn.execute(
            "SELECT run_id,content FROM episodic_memory WHERE id=?",
            (diff["episode_id"],),
        ).fetchone()
        verified = conn.execute(
            "SELECT run_id,status FROM verification_reports WHERE id=?",
            (diff["verification_report_id"],),
        ).fetchone()
        if (
            run is None
            or run[:3] != (packet["source"], packet["user_input"], output["status"])
            or not run[3]
            or episode
            != (
                trace.run_id,
                f"Usuario: {packet['user_input']}\nRespuesta: {output['response']}",
            )
            or verified != (trace.run_id, report["status"])
        ):
            raise ValueError("persisted database evidence mismatch")
    return {
        "run_id": trace.run_id,
        "status": "recovered",
        "scope": scope,
        "native_execution_attested": False,
        "artifact_consistency": True,
        "output_status": output["status"],
        "diagnostic": (
            "response_echo"
            if scope == "synthetic_shared_inference"
            and output["status"] == "blocked"
            and output.get("model_error") == "response_echo"
            and output.get("model_ok") is False
            else None
        ),
        "output_reference": refs["output.json"],
        "database_consistency": True,
        "authenticated": False,
        "learning_admitted": False,
        "production": False,
    }
