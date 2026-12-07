"""CI-only Android measurement of the frozen uncertainty protocol."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from teaching_receipt_candidate import digest
from teaching_uncertainty_candidate import evaluate, prompt_for, protocol
from triade.models.android_native_provider import (
    MODEL,
    MODEL_SHA,
    AndroidNativeProvider,
)

FROZEN_SHA = "c163a72bc7496c52b9b45545266fd782cdc02000093c59f140130ae3f32e60ff"


def _write(path: Path, data: Any) -> None:
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(path)


def measure(cache: str, transport: Any) -> str:
    plan = protocol()
    if digest(plan) != FROZEN_SHA or plan["model_sha256"] != MODEL_SHA:
        raise ValueError("frozen protocol or model mismatch")
    root = Path(cache) / "h13-uncertainty-evidence"
    root.mkdir(mode=0o700, exist_ok=False)
    provider = AndroidNativeProvider(
        lambda system, prompt, limit: str(transport.generate(system, prompt, limit))
    )
    rows = []
    before = int(transport.getCalls())
    _write(root / "protocol.json", plan)
    for trial in plan["trials"]:
        system, question = prompt_for(trial["trial_id"])
        output = provider.generate(
            MODEL, question, system=system, options=plan["options"]
        )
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
            return json.dumps({"status": "BLOCKED", "reason": output.error})
    calls = int(transport.getCalls()) - before
    if calls != 96:
        raise RuntimeError("native call count mismatch")
    receipt = {
        "model_sha256": MODEL_SHA,
        "backend": provider.provider,
        "protocol_sha256": FROZEN_SHA,
        "rows": rows,
    }
    anchor = digest(receipt)
    result = evaluate(receipt, expected_digest=anchor)
    report = {
        "status": "MEASURED",
        "native_calls": calls,
        "protocol": plan,
        "receipt": receipt,
        "receipt_sha256": anchor,
        "evaluation": result,
        "production_activated": False,
        "physical_device": False,
        "process_restart_verified": False,
        "context_freshness_certified": False,
    }
    _write(root / "report.json", report)
    return json.dumps(
        {
            "status": "MEASURED",
            "native_calls": calls,
            "decision": result["decision"],
            "production_activated": False,
        }
    )
