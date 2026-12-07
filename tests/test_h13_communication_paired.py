"""Synthetic receipt regression checks, not model inference."""

from pathlib import Path

import pytest

from triade.evaluation.communication_paired import evaluate_paired, fingerprint
from triade.evaluation.contracts import BenchmarkCase, BenchmarkSuite

MODEL = "a" * 64


def fixture():
    suite = BenchmarkSuite(
        suite_id="synthetic-communication",
        version="1",
        capability="communication",
        cases=tuple(
            BenchmarkCase(
                case_id=f"c{i}",
                capability="communication",
                input_payload={
                    "prompt": f"question {i}",
                    "baseline_system": "base",
                    "candidate_system": "base with fixed guidance",
                    "options": {"temperature": 0},
                },
                expected="correct",
                critical=i == 1,
            )
            for i in range(2)
        ),
    )
    rows = []
    for index, case in enumerate(suite.cases):
        arms = ("baseline", "candidate") if index == 0 else ("candidate", "baseline")
        for arm in arms:
            payload = case.input_payload
            rows.append(
                {
                    "case_id": case.case_id,
                    "arm": arm,
                    "ok": True,
                    "actual": "correct" if arm == "candidate" else "wrong",
                    "model_sha256": MODEL,
                    "prompt_sha256": fingerprint(payload["prompt"]),
                    "system_sha256": fingerprint(payload[f"{arm}_system"]),
                    "options_sha256": fingerprint(payload["options"]),
                    "tokens": 2,
                    "prompt_tokens": 10,
                    "duration_ns": 100,
                }
            )
    return suite, {
        "suite_sha256": fingerprint(suite.to_dict()),
        "model_sha256": MODEL,
        "context_isolation_verified": True,
        "rows": rows,
    }


def run(suite, receipt, tmp_path, **overrides):
    args = {
        "expected_receipt_sha": fingerprint(receipt),
        "expected_suite_sha": fingerprint(suite.to_dict()),
        "expected_model_sha": MODEL,
        "runs_dir": tmp_path,
    }
    return evaluate_paired(suite, receipt=receipt, **(args | overrides))


def test_comparison_and_costs(tmp_path: Path):
    suite, receipt = fixture()
    result = run(suite, receipt, tmp_path)
    assert result["decision"] == "improved"
    assert result["costs"]["candidate"]["tokens"] == 4
    assert result["native_provenance_certified"] is False
    assert result["promotion_allowed"] is False
    assert len(list(tmp_path.glob("*/evaluation.json"))) == 2


def test_critical_failure_veto_even_if_baseline_failed(tmp_path):
    suite, receipt = fixture()
    receipt["rows"][2]["actual"] = "wrong"
    result = run(suite, receipt, tmp_path)
    assert result["decision"] == "regressed"
    assert result["critical_failures"] == ["c1"]


@pytest.mark.parametrize(
    "field", ["prompt_sha256", "system_sha256", "options_sha256", "model_sha256"]
)
def test_wrong_capture_identity(tmp_path, field):
    suite, receipt = fixture()
    receipt["rows"][0][field] = "f" * 64
    with pytest.raises(ValueError, match="observation"):
        run(suite, receipt, tmp_path)
    assert not list(tmp_path.iterdir())


def test_reordered_or_missing_capture(tmp_path):
    suite, receipt = fixture()
    receipt["rows"][0], receipt["rows"][1] = receipt["rows"][1], receipt["rows"][0]
    with pytest.raises(ValueError):
        run(suite, receipt, tmp_path)
    receipt["rows"].pop()
    with pytest.raises(ValueError):
        run(suite, receipt, tmp_path)


def test_context_isolation_required(tmp_path):
    suite, receipt = fixture()
    receipt["context_isolation_verified"] = False
    with pytest.raises(ValueError, match="isolation"):
        run(suite, receipt, tmp_path)


def test_external_anchor_mismatch(tmp_path):
    suite, receipt = fixture()
    anchor = fingerprint(receipt)
    receipt["rows"][0]["actual"] = "tampered"
    with pytest.raises(ValueError, match="anchor"):
        run(suite, receipt, tmp_path, expected_receipt_sha=anchor)


def test_invalid_cost(tmp_path):
    suite, receipt = fixture()
    receipt["rows"][0]["tokens"] = True
    with pytest.raises(ValueError, match="cost"):
        run(suite, receipt, tmp_path)


def test_efficiency_keeps_missing_resource_measurements_unknown(tmp_path):
    suite, receipt = fixture()
    result = run(suite, receipt, tmp_path)
    assert result["efficiency"]["baseline"]["seconds_per_correct"] is None
    assert result["efficiency"]["candidate"]["tokens_per_correct"] == 12
    assert result["resource_observations"]["ram_peak_bytes"] is None
    assert result["resource_observations"]["energy_joules"] is None
    assert result["resource_observations"]["cpu_seconds"] is None


def test_missing_prompt_token_measurement_rejected(tmp_path):
    suite, receipt = fixture()
    del receipt["rows"][0]["prompt_tokens"]
    with pytest.raises(ValueError, match="cost"):
        run(suite, receipt, tmp_path)
