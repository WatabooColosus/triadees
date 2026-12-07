"""Registry binding tests use actual SQLite and synthetic teaching responses."""

import importlib
from pathlib import Path

import pytest

from triade.core.neuron_creator import NeuronCreator
from triade.core.neuron_registry import NeuronRegistry
from triade.core.neuron_trainer import NeuronTrainer
from triade.db import sqlite3

MOBILE = Path(__file__).resolve().parents[1] / "android-os-cognition"


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(MOBILE))
    receipt = importlib.import_module("teaching_receipt")
    gate = importlib.import_module("teaching_registry_binding")
    registry = NeuronRegistry(db_path=tmp_path / "formation.sqlite3")
    spec = NeuronCreator().create(
        name="neurona_aprendizaje_lab",
        mission="Evaluar transferencia de conocimiento repetible y verificable.",
        domain="learning",
        triggers=["verified_lesson"],
        inputs_allowed=["lesson"],
        outputs_allowed=["evaluation"],
        success_metrics=["accuracy"],
        evidence_required=["receipt"],
    )
    spec.status = "candidate"
    ident = registry.create_if_missing(spec)
    registry.store_training(ident, NeuronTrainer().evaluate(spec))
    answers = {case[0]: case[2] for case in receipt.CASES}
    rows = [
        {
            "case": case,
            "condition": condition,
            "actual": answers[case] if condition == "candidate" else "DESCONOCIDO",
        }
        for case, condition in receipt.schedule()
    ]
    sha = receipt.persist(tmp_path / "receipt.json", receipt.build_receipt(ident, rows))
    (tmp_path / "lesson.json").write_bytes(receipt.canonical(receipt.LESSON))
    args = {
        "receipt_sha": sha,
        "candidate_id": ident,
        "candidate_name": spec.name,
    }
    manifest = gate.inspect_binding(tmp_path, **args)
    args["expected_binding_sha"] = receipt.digest(manifest)
    return gate, args


def test_bound_hypothesis(tmp_path, evidence):
    gate, args = evidence
    result = gate.route_bound(tmp_path, **args)
    assert result["status"] == "HYPOTHESIS_ONLY"
    assert result["registry_binding_sha256"] == args["expected_binding_sha"]
    assert result["persisted"] is False
    assert result["native_provenance_verified"] is False
    assert result["competence_certified"] is False


@pytest.mark.parametrize("mutation", ["lesson", "state", "assessment", "contract"])
def test_mutation_denied(tmp_path, evidence, mutation):
    gate, args = evidence
    if mutation == "lesson":
        (tmp_path / "lesson.json").write_text('"changed"', encoding="utf-8")
    else:
        with sqlite3.connect(tmp_path / "formation.sqlite3") as con:
            if mutation == "state":
                con.execute("UPDATE neurons SET status='stable'")
            elif mutation == "assessment":
                con.execute("UPDATE neuron_training SET score=0")
            else:
                con.execute("UPDATE neurons SET contract_json='{}'")
    with pytest.raises(ValueError):
        gate.route_bound(tmp_path, **args)
