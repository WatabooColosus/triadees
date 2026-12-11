"""F1.6.3a: form an isolated candidate from verified misional evidence."""

import fcntl
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_central_inline_probe import PublicationFixture
from f1_metabolic_direction_probe import SensorFixture, select_need
from f1_metabolic_dispatch_probe import dispatch
from f1_metabolic_execution_probe import execute
from metabolic_continuity import tick

from triade.core.neuron_creator import NeuronCreator
from triade.core.neuron_registry import NeuronRegistry
from triade.core.neuron_trainer import NeuronTrainer
from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore

NAME = "neurona_integridad_metabolica_lab"


def form(directory, cycle_id, host):
    base = {
        "status": "BLOCKED",
        "activated": False,
        "learning_demonstrated": False,
        "production": False,
    }
    root = Path(directory).resolve()
    queue = root / "worker-probe-v1"
    queue_db = queue / "queue.db"
    if not queue_db.is_file():
        return {**base, "reason": "missing_mission"}
    with (root / "metabolic.lock").open("ab") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {**base, "reason": "ledger_busy"}
        selected = select_need(root, cycle_id, host)
        if selected["status"] != "PROPOSED":
            return {**base, "reason": selected["reason"]}
        proposal = selected["candidate"]
        store = AutonomousTaskStore(queue_db)
        with closing(sqlite3.connect(queue_db)) as con:
            row = con.execute(
                "SELECT task_id FROM autonomous_tasks WHERE idempotency_key=?",
                (proposal["idempotency_key"],),
            ).fetchone()
        if row is None:
            return {**base, "reason": "missing_mission"}
        ident = row[0]
        task = store.get(ident)
        payload = task["payload"]
        if (
            not re.fullmatch(r"task-[0-9a-f]{32}", ident)
            or task["status"] != "completed"
            or task["task_type"] != "pulse_check"
            or payload.get("scope") != "isolated_metabolic_mission"
            or payload.get("cycle_id") != cycle_id
            or payload.get("receipt_id") != proposal["receipt_id"]
            or not str(payload.get("central_run_id", "")).startswith("run-")
            or task["payload_hash"] != store.payload_hash(payload)
        ):
            return {**base, "reason": "unverified_mission"}
        try:
            bundle = CanonicalTaskArtifacts(queue, ident, attempt=task["attempt"])
            bundle.verify_completion(
                bundle.path, task, task["worker_id"], task["lease_generation"]
            )
            ref = bundle.path / "result.json"
            expected = {
                **payload,
                "task_id": ident,
                "status": "completed",
                "quick_check": "ok",
                "foreign_keys_ok": True,
            }
            if (
                task["result_ref"] != str(ref)
                or json.loads(ref.read_text()) != expected
            ):
                raise ValueError("result_identity")
            evidence = {
                "task_id": ident,
                "receipt_id": payload["receipt_id"],
                "central_run_id": payload["central_run_id"],
                "manifest_sha256": bundle.sha256(bundle.path / "manifest.json"),
                "result_sha256": bundle.sha256(ref),
            }
        except (OSError, ValueError, KeyError, TypeError):
            return {**base, "reason": "invalid_evidence"}
        if select_need(root, cycle_id, host)["status"] != "PROPOSED":
            return {**base, "reason": "admission_changed"}
        db = root / "formation-lab.sqlite3"
        registry = NeuronRegistry(db_path=db)
        spec = NeuronCreator().create(
            name=NAME,
            mission="Auditar integridad del registro metabólico de forma repetible.",
            domain="maintenance",
            rules=["Solo observar y proponer verificación."],
            triggers=["verified_metabolic_mission"],
            inputs_allowed=["canonical_mission_evidence"],
            outputs_allowed=["verification_proposal"],
            success_metrics=["verified_receipt", "no_duplicate_mission"],
            evidence_required=["receipt_id", "manifest_sha256", "result_sha256"],
            risk_level="low",
            resource_profile={"model_calls": 0},
            training_requirements={"independent_evaluation_required": True},
        )
        spec.status = "candidate"
        contract = {
            "scope": "isolated_formation",
            "specification": spec.to_dict(),
            "origin": evidence,
        }
        existing = registry.get_neuron(NAME)
        if existing is not None and (
            existing["contract_json"] != contract or existing["status"] != "candidate"
        ):
            return {**base, "reason": "candidate_conflict"}
        neuron_id = registry.create_if_missing(spec, contract)
        evaluation = NeuronTrainer().evaluate(spec)
        if evaluation.status not in {"experimental_candidate", "candidate"}:
            return {**base, "reason": "structural_evaluation_rejected"}
        recommendation = evaluation.status
        # The original store updates the neuron status to the evaluation
        # status. Explicitly cap this isolated assessment at candidate.
        evaluation.status = "candidate"
        evaluation.required_human_review = True
        training = registry.list_training(neuron_id, limit=2)
        if not training:
            registry.store_training(neuron_id, evaluation)
        elif len(training) != 1:
            return {**base, "reason": "duplicate_assessment"}
        elif training[0]["training_data"] != evaluation.to_dict():
            return {**base, "reason": "assessment_integrity_mismatch"}
        reopened = NeuronRegistry(db_path=db)
        saved = reopened.get_neuron(NAME)
        if (
            saved["id"] != neuron_id
            or saved["status"] != "candidate"
            or saved["contract_json"] != contract
            or len(reopened.list_training(neuron_id, limit=2)) != 1
        ):
            return {**base, "reason": "formation_not_verified"}
        return {
            **base,
            "status": "PASS",
            "candidate_id": neuron_id,
            "candidate_status": saved["status"],
            "structural_score": evaluation.score,
            "trainer_recommendation": recommendation,
            "evidence": evidence,
        }


def run(package):
    import triade.core.neuron_creator as creator

    expected = package / "triade/core/neuron_creator.py"
    assert Path(creator.__file__).resolve() == expected.resolve()
    with TemporaryDirectory(prefix="f1-formation-") as directory:
        root = Path(directory)
        host = PublicationFixture()
        cycle = tick(root, SensorFixture())["cycle_id"]
        db = root / "formation-lab.sqlite3"
        assert form(root, cycle, host)["status"] == "BLOCKED"
        mission = dispatch(root, cycle, host)
        assert form(root, cycle, host)["status"] == "BLOCKED"
        assert not db.exists()
        assert execute(root, cycle, host)["status"] == "PASS"
        denied = form(root, cycle, PublicationFixture(allowed=False))
        assert denied["status"] == "BLOCKED" and not db.exists()
        NeuronRegistry(db_path=db)
        with closing(sqlite3.connect(db)) as con:
            identity = con.execute("SELECT * FROM identity_core ORDER BY id").fetchall()
            memory = con.execute(
                "SELECT * FROM semantic_documents ORDER BY id"
            ).fetchall()
        assert len(identity) == 6
        result = form(root, cycle, host)
        assert result["status"] == "PASS", result
        assert result["candidate_status"] == "candidate"
        assert result["evidence"]["task_id"] == mission["task_id"]
        assert result["evidence"]["central_run_id"] == mission["central_run_id"]
        assert form(root, cycle, host) == result
        registry = NeuronRegistry(db_path=db)
        assert len(registry.list_neurons()) == 1
        assert len(registry.list_training(result["candidate_id"])) == 1
        with closing(sqlite3.connect(db)) as con:
            assert (
                con.execute("SELECT * FROM identity_core ORDER BY id").fetchall()
                == identity
            )
            assert (
                con.execute("SELECT * FROM semantic_documents ORDER BY id").fetchall()
                == memory
            )
            assert con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        with closing(sqlite3.connect(db)) as con:
            con.execute("UPDATE neuron_training SET training_data='{}'")
            con.commit()
        assert form(root, cycle, host)["reason"] == "assessment_integrity_mismatch"
        task = AutonomousTaskStore(root / "worker-probe-v1" / "queue.db").get(
            mission["task_id"]
        )
        Path(task["result_ref"]).write_text("{}")
        assert form(root, cycle, host)["reason"] == "invalid_evidence"
        assert len(registry.list_training(result["candidate_id"])) == 1
        return {
            "status": "PASS",
            "scope": "isolated_evidence_bound_candidate_formation",
            "original_creator": True,
            "original_trainer": True,
            "original_registry": True,
            "duplicate_assessment_prevented": True,
            "tampered_assessment_denied": True,
            "unverified_missions_denied": True,
            "stable_memory_unchanged": True,
            "activated": False,
            "learning_demonstrated": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
