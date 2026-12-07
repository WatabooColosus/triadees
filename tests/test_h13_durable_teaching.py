"""A13 integration regression: real registry, simulated native transport."""

import importlib
import json
from pathlib import Path

import pytest

from triade.core.neuron_registry import NeuronRegistry

MOBILE = Path(__file__).resolve().parents[1] / "android-os-cognition"


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(MOBILE))
    return (
        importlib.import_module("durable_teaching_probe"),
        importlib.import_module("teaching_receipt"),
    )


class FixtureTransport:
    """Deterministic responses, not native inference evidence."""

    def __init__(self, contract, *, wrong_model=False, bad_control=False):
        self.contract = contract
        self.wrong_model = wrong_model
        self.bad_control = bad_control
        self.calls = []

    def getCalls(self):
        return len(self.calls)

    def generate(self, system, question, limit):
        case = next(c for c in self.contract.CASES if c[1] == question)
        taught = self.contract.LESSON in system
        condition = "candidate" if taught else "baseline"
        self.calls.append((case[0], condition))
        assert limit == 16
        answer = case[2] if taught else "DESCONOCIDO"
        if self.bad_control and taught and case[0] == "n2":
            answer = "NORI"
        return json.dumps(
            {
                "status": "PASS",
                "model_sha256": (
                    "0" * 64 if self.wrong_model else self.contract.MODEL_SHA
                ),
                "generated_tokens": 1,
                "response": answer,
            }
        )


def test_real_registry_and_receipt_reopen(tmp_path, modules):
    probe, contract = modules
    transport = FixtureTransport(contract)
    summary = json.loads(probe.measure(tmp_path, transport))
    root = tmp_path / "h13-teaching-evidence"
    registry = NeuronRegistry(db_path=root / "formation.sqlite3")
    rows = registry.list_neurons()
    assert len(rows) == 1
    row = rows[0]
    training = registry.list_training(row["id"])
    assert len(training) == 1
    assert row["id"] == summary["candidate_id"]
    assert row["status"] == training[0]["status"]
    assert row["status"] == summary["candidate_status"]
    assert row["status"] in {"candidate", "experimental_candidate"}
    assert transport.calls == contract.schedule()
    receipt = contract.verify(
        root / "receipt.json",
        expected_sha=summary["receipt_sha256"],
        candidate_id=row["id"],
    )
    assert receipt["baseline_correct"] == 2
    assert receipt["candidate_correct"] == 6
    assert receipt["decision"] == "improved"
    assert receipt["production_activated"] is False
    assert receipt["competence_certified"] is False
    with pytest.raises(FileExistsError):
        probe.measure(tmp_path, transport)
    assert len(transport.calls) == 12


def test_wrong_model_cannot_publish_receipt(tmp_path, modules):
    probe, contract = modules
    with pytest.raises(RuntimeError, match="Native inference evidence"):
        probe.measure(tmp_path, FixtureTransport(contract, wrong_model=True))
    root = tmp_path / "h13-teaching-evidence"
    assert not (root / "receipt.json").exists()


def test_negative_control_is_audit_only(tmp_path, modules):
    probe, contract = modules
    summary = json.loads(
        probe.measure(tmp_path, FixtureTransport(contract, bad_control=True))
    )
    assert summary["decision"] == "regressed"
    assert summary["controls_pass"] is False
    assert summary["production_activated"] is False
    assert summary["competence_certified"] is False
