"""CI-only adapter to the actual embedded native transport, no profile DB."""
import json
from pathlib import Path

from mobile_cycle import run_slice
from pv21_knowledge_probe import evaluate
from triade.models.android_native_provider import AndroidNativeProvider


def run(root, transport):
    root = Path(root)
    if root.exists():
        raise ValueError("fresh lab root required")
    root.mkdir()
    provider = AndroidNativeProvider(transport.generate)
    report = evaluate(
        lambda question: run_slice(
            root, question, provider, model_hypothalamus=False
        )
    )
    report["transport_calls"] = int(transport.getCalls())
    report["execution_context"] = "isolated_android_ci_emulator"
    report["production_profile_used"] = False
    return json.dumps(report, sort_keys=True)
