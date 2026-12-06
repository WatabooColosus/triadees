"""Regression tests for the hybrid hypothalamus safety floor."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from triade.core.contracts import InputPacket
from triade.core.hypothalamus import Hypothalamus
from triade.models.ollama_client import ModelResult


@pytest.mark.parametrize(
    ("proposed_risk", "expected"),
    [
        ("low", "medium"),
        ("medium", "medium"),
        ("high", "high"),
        ("critical", "critical"),
    ],
)
def test_neural_risk_cannot_lower_rule_floor(
    tmp_path: Path, proposed_risk: str, expected: str
) -> None:
    client = MagicMock()
    client.generate.return_value = ModelResult(
        ok=True,
        text=json.dumps({"risk": proposed_risk, "tone": "constructive"}),
        model="test-fixture",
        provider="native-test-fixture",
    )
    hyp = Hypothalamus(
        model_client=client,
        model_name="test-fixture",
        db_path=str(tmp_path / "runtime.db"),
    )
    # Isolate the actual analyze path from run persistence, which requires a
    # preexisting run row. This test does not exercise native inference.
    hyp.state_store = None
    signal = hyp.analyze(InputPacket(user_input="Revisa cómo borrar un archivo"))
    assert signal.risk == expected
    assert hyp.last_model_result["provider"] == "native-test-fixture"
    assert hyp.last_model_result["ok"] is True


def test_nonfinite_or_boolean_pv7_uses_fallback() -> None:
    fallback = {"humildad": 0.6, "generosidad": 0.7, "respeto": 0.8}
    result = Hypothalamus._safe_pv7(
        {"humildad": float("nan"), "generosidad": float("inf"), "respeto": True},
        fallback,
    )
    assert all(result[key] == value for key, value in fallback.items())


def test_failed_native_provider_retains_rules(tmp_path: Path) -> None:
    client = MagicMock()
    client.generate.return_value = ModelResult(
        ok=False,
        text="",
        model="test-fixture",
        provider="native-test-fixture",
        error="unsupported_contract",
    )
    hyp = Hypothalamus(
        model_client=client,
        model_name="test-fixture",
        db_path=str(tmp_path / "runtime.db"),
    )
    hyp.state_store = None
    signal = hyp.analyze(InputPacket(user_input="Revisa cómo borrar un archivo"))
    assert signal.risk == "medium"
    assert hyp.last_model_result["provider"] == "native-test-fixture"
    assert hyp.last_model_result["ok"] is False
