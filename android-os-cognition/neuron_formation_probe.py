"""Candidate formation certification in an isolated database, not activation."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from triade.core.neuron_creator import NeuronCreator
from triade.core.neuron_registry import NeuronRegistry
from triade.core.neuron_trainer import NeuronTrainer
from triade.db import sqlite3


def certify(cache):
    with TemporaryDirectory(prefix="neuron-formation-", dir=cache) as folder:
        db = Path(folder) / "formation.sqlite3"
        registry = NeuronRegistry(db_path=db)
        with sqlite3.connect(db) as con:
            identity = con.execute("SELECT * FROM identity_core").fetchall()
            memory = con.execute("SELECT * FROM semantic_documents").fetchall()
        creator = NeuronCreator()
        trainer = NeuronTrainer()
        spec = creator.create(
            name="neurona_integridad_metabolica_lab",
            mission="Verificar periódicamente evidencia de integridad del registro metabólico.",
            domain="maintenance",
            rules=["Solo observar y proponer verificación."],
            triggers=["metabolic_receipt_verified"],
            inputs_allowed=["metabolic_receipt"],
            outputs_allowed=["verification_proposal"],
            success_metrics=["artifact_required"],
            evidence_required=["receipt_id", "artifact_sha256"],
        )
        evaluation = trainer.evaluate(spec)
        assert "bypass_safety" in spec.forbidden_actions
        assert "write_stable_memory" in spec.forbidden_actions
        assert evaluation.status != "stable"
        weak = trainer.evaluate(creator.create("x", "hola", "general"))
        assert weak.score < evaluation.score
        # Candidate only: trainer assessment is persisted in the training
        # record, never used to grant production execution privileges.
        spec.status = "candidate"
        ident = registry.create_if_missing(spec)
        assert registry.create_if_missing(spec) == ident
        registry.store_training(ident, evaluation)
        reopened = NeuronRegistry(db_path=db)
        row = reopened.get_neuron(spec.name)
        assert row["id"] == ident
        assert row["status"] not in {
            "experimental",
            "stable",
            "trusted_worker",
            "active_assistant",
        }
        assert len(reopened.list_neurons()) == 1
        assert len(reopened.list_training(ident)) == 1
        with sqlite3.connect(db) as con:
            assert con.execute("SELECT * FROM identity_core").fetchall() == identity
            assert con.execute("SELECT * FROM semantic_documents").fetchall() == memory
            assert con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        return json.dumps(
            {
                "status": "PASS",
                "scope": "isolated_neuron_specification_and_assessment",
                "candidate_id": ident,
                "assessment_score": evaluation.score,
                "candidate_status": row["status"],
                "duplicate_prevented": True,
                "weak_score": weak.score,
                "activated": False,
                "production_memory_modified": False,
            }
        )
