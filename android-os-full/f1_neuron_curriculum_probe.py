"""F1.6.3b1: narrow procedural curriculum, isolated and never authoritative."""

import json
import sqlite3
import sys
from contextlib import closing
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_central_inline_probe import PublicationFixture
from f1_metabolic_direction_probe import SensorFixture
from f1_metabolic_dispatch_probe import dispatch
from f1_metabolic_execution_probe import execute
from f1_neuron_formation_probe import form
from metabolic_continuity import tick

from triade.runtime.task_artifacts import CanonicalTaskArtifacts
from triade.runtime.task_leases import AutonomousTaskStore

FEATURES = ("completed", "receipt_bound", "bundle_verified", "result_truthful")


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def observe(root, ident, receipt):
    """Read-only feature extraction; not a permission or a worker."""
    root = Path(root).resolve()
    queue = root / "worker-probe-v1"
    result = dict.fromkeys(FEATURES, False)
    with closing(sqlite3.connect(queue / "queue.db")) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT * FROM autonomous_tasks WHERE task_id=?", (ident,)
        ).fetchone()
    if row is None:
        return result
    task = dict(row)
    payload = json.loads(task["payload_json"])
    result["completed"] = task["status"] == "completed"
    result["receipt_bound"] = (
        task["task_type"] == "pulse_check"
        and payload.get("scope") == "isolated_metabolic_mission"
        and payload.get("receipt_id") == receipt
        and task["payload_hash"] == AutonomousTaskStore.payload_hash(payload)
    )
    bundle = CanonicalTaskArtifacts(queue, ident, attempt=task["attempt"])
    ref = bundle.path / "result.json"
    try:
        bundle.verify_completion(
            bundle.path, task, task["worker_id"], task["lease_generation"]
        )
        result["bundle_verified"] = task["result_ref"] == str(ref)
    except (OSError, ValueError, TypeError, KeyError):
        pass
    expected = {
        **payload,
        "status": "completed",
        "task_id": ident,
        "quick_check": "ok",
        "foreign_keys_ok": True,
    }
    try:
        result["result_truthful"] = json.loads(ref.read_text()) == expected
    except (OSError, ValueError, TypeError):
        pass
    return result


def predict(rule, features):
    return bool(rule) and all(features[name] is True for name in rule)


def teach(examples):
    """Select the smallest conjunction consistent with labeled demonstrations."""
    if {label for _, label in examples} != {True, False}:
        raise ValueError("both training labels required")
    for size in range(1, len(FEATURES) + 1):
        for rule in combinations(FEATURES, size):
            if all(predict(rule, values) is label for values, label in examples):
                return list(rule)
    raise ValueError("inconsistent curriculum: " + json.dumps(examples, sort_keys=True))


def rehash_result(bundle, patch):
    ref = bundle.path / "result.json"
    result = json.loads(ref.read_text())
    ref.write_text(json.dumps({**result, **patch}, sort_keys=True))
    path = bundle.path / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["artifact_hashes"]["result.json"] = bundle.sha256(ref)
    manifest["result_hash"] = bundle.sha256(ref)
    path.write_text(json.dumps(manifest, sort_keys=True))


def specimen(root, fault, *, later=False):
    """Generate a fresh canonical mission and apply a predefined mutation."""
    root = Path(root).resolve()
    host = PublicationFixture()
    cycle = tick(root, SensorFixture())["cycle_id"]
    if later:
        cycle = tick(root, SensorFixture())["cycle_id"]
    mission = dispatch(root, cycle, host)
    assert execute(root, cycle, host)["status"] == "PASS"
    queue = root / "worker-probe-v1"
    db = queue / "queue.db"
    ident = mission["task_id"]
    receipt = mission["receipt_id"]
    bundle = CanonicalTaskArtifacts(queue, ident)
    if fault == "pending":
        with closing(sqlite3.connect(db)) as con:
            con.execute(
                "UPDATE autonomous_tasks SET status='pending' WHERE task_id=?",
                (ident,),
            )
            con.commit()
    elif fault == "wrong_receipt":
        receipt = "not-the-original-receipt"
    elif fault == "missing_log":
        (bundle.path / "stdout.log").unlink()
    elif fault == "false_integrity":
        rehash_result(bundle, {"quick_check": "failed"})
    elif fault == "wrong_generation":
        with closing(sqlite3.connect(db)) as con:
            con.execute(
                "UPDATE autonomous_tasks SET lease_generation=lease_generation+1 "
                "WHERE task_id=?",
                (ident,),
            )
            con.commit()
    elif fault == "tampered_log":
        (bundle.path / "stderr.log").write_text("altered")
    elif fault == "false_foreign_keys":
        rehash_result(bundle, {"foreign_keys_ok": False})
    elif fault == "wrong_result_ref":
        with closing(sqlite3.connect(db)) as con:
            con.execute(
                "UPDATE autonomous_tasks SET result_ref=? WHERE task_id=?",
                (str(queue / "wrong.json"), ident),
            )
            con.commit()
    elif fault != "valid":
        raise ValueError("unknown specimen")
    return observe(root, ident, receipt)


def run(package):
    import triade.runtime.task_artifacts as artifacts

    expected = package / "triade/runtime/task_artifacts.py"
    assert Path(artifacts.__file__).resolve() == expected.resolve()
    training = (
        ("valid", True),
        ("pending", False),
        ("wrong_receipt", False),
        ("missing_log", False),
        ("false_integrity", False),
    )
    transfer = (
        ("valid", True),
        ("wrong_generation", False),
        ("tampered_log", False),
        ("false_foreign_keys", False),
        ("wrong_result_ref", False),
        ("valid", True),
    )
    with TemporaryDirectory(prefix="f1-procedural-curriculum-") as folder:
        root = Path(folder)
        origin = root / "origin"
        host = PublicationFixture()
        cycle = tick(origin, SensorFixture())["cycle_id"]
        dispatch(origin, cycle, host)
        assert execute(origin, cycle, host)["status"] == "PASS"
        candidate = form(origin, cycle, host)
        assert candidate["status"] == "PASS"
        examples = [
            (specimen(root / f"train-{i}", fault), label)
            for i, (fault, label) in enumerate(training)
        ]
        rule = teach(examples)
        assert set(rule) == set(FEATURES)
        # Android app-private storage can be reached through equivalent aliases.
        # Keep the persisted result_ref comparison strict against canonical paths.
        alias = root / "cache-alias"
        alias.symlink_to(root, target_is_directory=True)
        alias_valid = specimen(alias / "alias-valid", "valid", later=True)
        assert alias_valid == dict.fromkeys(FEATURES, True)
        alias_invalid = specimen(alias / "alias-invalid", "wrong_result_ref")
        assert alias_invalid["bundle_verified"] is False
        lesson = {
            "candidate_id": candidate["candidate_id"],
            "origin": candidate["evidence"],
            "training_sha256": digest(examples),
            "rule": rule,
            "scope": "isolated_procedural_rule",
        }
        path = root / "lesson.json"
        path.write_text(json.dumps(lesson, sort_keys=True))
        frozen = json.loads(path.read_text())
        assert digest(frozen) == digest(lesson)
        outcomes = []
        for i, (fault, label) in enumerate(transfer):
            values = specimen(root / f"transfer-{i}", fault, later=True)
            outcomes.append(
                {
                    "case": i,
                    "expected": label,
                    "baseline": predict([], values),
                    "trained": predict(frozen["rule"], values),
                }
            )
        before = sum(row["baseline"] is row["expected"] for row in outcomes)
        after = sum(row["trained"] is row["expected"] for row in outcomes)
        assert after == len(transfer) and before < after
        assert all(
            row["trained"] is row["expected"]
            for row in outcomes
            if row["baseline"] is row["expected"]
        )
        return {
            "status": "PASS",
            "scope": "isolated_rule_induction_transfer_benchmark",
            "training_cases": len(training),
            "canonical_alias_verified": True,
            "incorrect_result_ref_denied": True,
            "transfer_cases": len(transfer),
            "baseline_correct": before,
            "trained_correct": after,
            "lesson_sha256": digest(frozen),
            "outcomes": outcomes,
            "model_calls": 0,
            "weights_updated": False,
            "general_learning_demonstrated": False,
            "promotion_allowed": False,
            "production": False,
        }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]).resolve()), sort_keys=True))
