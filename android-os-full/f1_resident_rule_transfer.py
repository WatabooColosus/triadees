"""Freeze a revised procedural rule before unseen fault-family transfer."""

import fcntl
import json
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from canonical_mission_evidence import verified
from f1_resident_education_corpus import Host, fresh, project
from f1_resident_hybrid_review import predict, teach
from f1_resident_projection import relations

from triade.runtime.task_artifacts import CanonicalTaskArtifacts

DEVELOPMENT = (
    "valid",
    "wrong_receipt",
    "wrong_generation",
    "changed_log",
    "false_result",
    "pending",
    "wrong_reference",
    "quick_check_failed",
    "changed_stderr",
    "wrong_central",
    "wrong_manifest",
)
TRANSFER = (
    (),
    (),
    (),
    (),
    ("wrong_receipt", "changed_stderr"),
    ("wrong_central", "false_result"),
    ("wrong_manifest", "pending"),
    ("wrong_generation", "wrong_reference"),
    ("changed_log", "quick_check_failed"),
    ("wrong_worker",),
    ("wrong_payload_hash",),
    ("wrong_cycle",),
    ("wrong_worker", "wrong_receipt"),
    ("wrong_payload_hash", "wrong_manifest"),
)
CORE = {
    "wrong_receipt",
    "wrong_generation",
    "changed_log",
    "false_result",
    "pending",
    "wrong_reference",
}


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def specimen(root, faults):
    mission = fresh(root, Host())
    queue = root / "canonical-maintenance-v1"
    bundle = CanonicalTaskArtifacts(queue, mission["task_id"])
    manifest_path = bundle.path / "manifest.json"
    result_path = bundle.path / "result.json"
    for fault in faults:
        if fault in CORE:
            mission, _ = project(root, mission, fault)
        elif fault == "quick_check_failed":
            result = json.loads(result_path.read_text())
            result["quick_check"] = "failed"
            result_path.write_text(json.dumps(result, sort_keys=True))
            manifest = json.loads(manifest_path.read_text())
            result_hash = bundle.sha256(result_path)
            manifest["artifact_hashes"]["result.json"] = result_hash
            manifest["result_hash"] = result_hash
            manifest_path.write_text(json.dumps(manifest, sort_keys=True))
            mission["artifact_sha256"] = bundle.sha256(manifest_path)
        elif fault == "changed_stderr":
            (bundle.path / "stderr.log").write_text("changed")
        elif fault == "wrong_central":
            mission["central_run_id"] = "run-unrelated"
        elif fault == "wrong_manifest":
            mission["artifact_sha256"] = "0" * 64
        elif fault == "wrong_cycle":
            mission["cycle_id"] += 1
        elif fault in ("wrong_worker", "wrong_payload_hash"):
            with closing(sqlite3.connect(queue / "queue.db")) as con:
                if fault == "wrong_worker":
                    con.execute("UPDATE autonomous_tasks SET worker_id='unrelated'")
                else:
                    con.execute(
                        "UPDATE autonomous_tasks SET payload_hash=?", ("0" * 64,)
                    )
                con.commit()
        else:
            raise ValueError("unknown fixture")
    with (root / "metabolic.lock").open("ab") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        with closing(
            sqlite3.connect((queue / "queue.db").as_uri() + "?mode=ro", uri=True)
        ) as con:
            con.row_factory = sqlite3.Row
            task = dict(
                con.execute(
                    "SELECT * FROM autonomous_tasks WHERE task_id=?",
                    (mission["task_id"],),
                ).fetchone()
            )
        payload = json.loads(task["payload_json"])
        manifest = json.loads(manifest_path.read_text())
        result = json.loads(result_path.read_text())
        # Local observations only; neither the canonical verdict nor a
        # conjunction of every condition is exposed to the rule learner.
        facts = relations(
            {
                "estado_tarea": task["status"],
                "recibo_solicitado": mission["receipt_id"],
                "recibo_registrado": payload["receipt_id"],
                "generacion_manifiesto": manifest["lease_generation"],
                "generacion_registrada": task["lease_generation"],
                "hash_log_actual": bundle.sha256(bundle.path / "stdout.log"),
                "hash_log_registrado": manifest["artifact_hashes"]["stdout.log"],
                "referencia_real": str(result_path),
                "referencia_registrada": task["result_ref"],
                "quick_check": result["quick_check"],
                "foreign_keys_ok": result["foreign_keys_ok"],
            }
        )
        facts.update(
            hashes_stderr_coinciden=(
                bundle.sha256(bundle.path / "stderr.log")
                == manifest["artifact_hashes"]["stderr.log"]
            ),
            central_coincide=mission["central_run_id"] == payload["central_run_id"],
            manifiesto_coincide=(
                bundle.sha256(manifest_path) == mission["artifact_sha256"]
            ),
        )
        reference = verified(root, mission)
    if reference is not (not faults):
        raise ValueError("canonical fixture label mismatch")
    return facts, reference


def score(outcomes, name):
    valid = [row for row in outcomes if row["expected"]]
    invalid = [row for row in outcomes if not row["expected"]]
    tp = sum(row[name] for row in valid)
    tn = sum(not row[name] for row in invalid)
    return {
        "correct": tp + tn,
        "total": len(outcomes),
        "true_accepts": tp,
        "false_accepts": len(invalid) - tn,
        "balanced_accuracy": (tp / len(valid) + tn / len(invalid)) / 2,
    }


def run():
    with TemporaryDirectory(prefix="f1-rule-transfer-") as directory:
        parent = Path(directory)
        development = [
            specimen(
                parent / "development" / str(i) / "resident-metabolism-v1",
                () if fault == "valid" else (fault,),
            )
            for i, fault in enumerate(DEVELOPMENT)
        ]
        initial = teach(development[:8])
        revised = teach(development)
        rule = {
            "scope": "experimental_local_procedural_rule",
            "rule": revised,
            "development_sha256": digest(development),
            "promotion_allowed": False,
            "execution_authorized": False,
        }
        frozen = parent / "rule.json"
        frozen.write_text(json.dumps(rule, sort_keys=True))
        fingerprint = digest(rule)
        recovered = json.loads(frozen.read_text())
        assert digest(recovered) == fingerprint
        outcomes = []
        for i, faults in enumerate(TRANSFER):
            facts, expected = specimen(
                parent / "transfer" / str(i) / "resident-metabolism-v1", faults
            )
            proposed = predict(recovered["rule"], facts)
            outcomes.append(
                {
                    "case": i,
                    "faults": faults,
                    "expected": expected,
                    "initial": predict(initial, facts),
                    "revised": proposed,
                    "guarded": proposed and expected,
                }
            )
        assert digest(json.loads(frozen.read_text())) == fingerprint
        return {
            "status": "PASS",
            "scope": "frozen_rule_compositional_transfer",
            "initial_rule": initial,
            "revised_rule": revised,
            "rule_sha256": fingerprint,
            "development_cases": len(development),
            "transfer_cases": len(outcomes),
            "unseen_fault_families": [
                "wrong_worker",
                "wrong_payload_hash",
                "wrong_cycle",
            ],
            "scores": {
                name: score(outcomes, name)
                for name in ("initial", "revised", "guarded")
            },
            "outcomes": outcomes,
            "guarded_score_is_not_independent_learning": True,
            "model_calls": 0,
            "weights_updated": False,
            "retention_measured": False,
            "production": False,
            "promotion_allowed": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
