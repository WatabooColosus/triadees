"""CI-only native context transfer measurement; no model weight update."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from teaching_lesson_candidate import recover_context, save_lesson
from teaching_receipt_candidate import digest, protocol
from teaching_receipt_store_candidate import reopen_receipt, save_receipt
from triade.models.android_native_provider import (
    MODEL,
    MODEL_SHA,
    AndroidNativeProvider,
)


def measure(cache: str, transport: Any) -> str:
    root = Path(cache) / "h13-teaching-evidence"
    root.mkdir(mode=0o700, exist_ok=False)
    plan = protocol()
    plan_sha = digest(plan)
    scope = {"profile": "synthetic-lab", "candidate": "native-context-transfer"}
    lesson_db = root / "lessons.db"
    anchor = save_lesson(
        lesson_db,
        **scope,
        protocol_sha=plan_sha,
        lesson=plan["lesson"],
        irrelevant=plan["irrelevant"],
    )
    provider = AndroidNativeProvider(
        lambda system, prompt, limit: str(transport.generate(system, prompt, limit))
    )
    rows = []
    before = int(transport.getCalls())
    for trial in plan["trials"]:
        context = recover_context(
            lesson_db,
            **scope,
            protocol_sha=plan_sha,
            expected_anchor=anchor,
            condition=trial["condition"],
        )
        output = provider.generate(
            MODEL,
            trial["question"],
            system="Responde solo NORI, VEK o DESCONOCIDO. " + context,
            options={"num_predict": 16},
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
        (root / "partial.json").write_text(
            json.dumps(rows, ensure_ascii=False), encoding="utf-8"
        )
        if not output.ok:
            return json.dumps({"status": "BLOCKED", "reason": output.error})
    calls = int(transport.getCalls()) - before
    if calls != len(plan["trials"]):
        raise RuntimeError("native call count mismatch")
    receipt = {
        "model_sha256": MODEL_SHA,
        "backend": provider.provider,
        "protocol_sha256": plan_sha,
        "rows": rows,
    }
    receipt_db = root / "receipts.db"
    receipt_anchor = save_receipt(
        receipt_db, **scope, receipt=receipt, model_sha=MODEL_SHA
    )
    result = reopen_receipt(
        receipt_db, **scope, expected_anchor=receipt_anchor, model_sha=MODEL_SHA
    )
    report = {
        "status": "MEASURED",
        "native_calls": calls,
        "protocol": plan,
        "receipt": receipt,
        "scope": scope,
        "lesson_anchor": anchor,
        "receipt_anchor": receipt_anchor,
        "evaluation": result,
        "production_activated": False,
        "physical_device": False,
        "process_restart_verified": False,
        "context_freshness_certified": False,
    }
    (root / "report.json").write_text(
        json.dumps(report, ensure_ascii=False), encoding="utf-8"
    )
    return json.dumps(
        {
            "status": "MEASURED",
            "native_calls": calls,
            "decision": result["decision"],
            "production_activated": False,
        }
    )
