"""Isolated real-transport entrypoint for Android CI, not an app action."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from cycle_probe import run
from pv21_knowledge_probe import CASE_IDS, evaluate


def probe(root, transport):
    """Exactly one sequential current-input cycle per fixed benchmark case."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    before = int(transport.getCalls())
    with TemporaryDirectory(prefix="pv21-", dir=root) as stage:
        report = evaluate(lambda question: json.loads(run(stage, question, transport)))
    calls = int(transport.getCalls()) - before
    return json.dumps(
        {
            "report": report,
            "transport_calls": calls,
            "expected_cases": len(CASE_IDS),
            "scope": "isolated_rules_only_mobile_cycle",
            "personal_memory_used": False,
            "production_learning": False,
        },
        sort_keys=True,
    )
