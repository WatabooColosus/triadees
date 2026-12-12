"""Isolated procedural rule induction; canonical verification remains authoritative."""

import fcntl
import json
import sys
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from canonical_mission_evidence import verified
from f1_resident_education_corpus import Host, fresh, project
from f1_resident_projection import project as freeze_projection
from f1_resident_projection import relations

from triade.runtime.task_artifacts import CanonicalTaskArtifacts

DEVELOPMENT = ("quick_check_failed", False)
TRANSFER = (
    ("valid_new_a", True),
    ("valid_new_b", True),
    ("quick_check_failed", False),
    ("wrong_receipt", False),
    ("wrong_generation", False),
    ("changed_log", False),
    ("false_result", False),
    ("pending", False),
    ("wrong_reference", False),
    ("changed_stderr", False),
    ("wrong_central", False),
    ("wrong_manifest", False),
    ("missing_log", False),
    ("combined", False),
)


def predict(rule, facts):
    return bool(rule) and all(facts.get(key) is True for key in rule)


def teach(examples):
    names = sorted(examples[0][0])
    for size in range(1, len(names) + 1):
        for rule in combinations(names, size):
            if all(predict(rule, facts) is label for facts, label in examples):
                return list(rule)
    raise ValueError("no consistent local rule")


def specimen(root, fault, expected):
    mission = fresh(root, Host())
    bundle = CanonicalTaskArtifacts(
        root / "canonical-maintenance-v1", mission["task_id"]
    )
    if fault == "quick_check_failed":
        result_path = bundle.path / "result.json"
        result = json.loads(result_path.read_text())
        result["quick_check"] = "failed"
        result_path.write_text(json.dumps(result, sort_keys=True))
        manifest_path = bundle.path / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        digest = bundle.sha256(result_path)
        manifest["artifact_hashes"]["result.json"] = digest
        manifest["result_hash"] = digest
        manifest_path.write_text(json.dumps(manifest, sort_keys=True))
        mission["artifact_sha256"] = bundle.sha256(manifest_path)
    elif fault == "changed_stderr":
        (bundle.path / "stderr.log").write_text("altered")
    elif fault == "wrong_central":
        mission["central_run_id"] = "run-unrelated"
    elif fault == "wrong_manifest":
        mission["artifact_sha256"] = "0" * 64
    elif fault == "missing_log":
        (bundle.path / "stdout.log").unlink()
    elif fault == "combined":
        mission, _ = project(root, mission, "wrong_receipt")
        fault = "false_result"
    try:
        mission, values = project(root, mission, fault)
        facts = relations(values)
    except (OSError, ValueError, KeyError):
        facts = {}
    with (root / "metabolic.lock").open("ab") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        reference = verified(root, mission)
    if reference is not expected:
        raise ValueError("canonical reference disagrees with fixture")
    return facts, reference


def run(source):
    plan = freeze_projection(source)
    examples = [(row["facts"], row["expected"]) for row in plan["cases"]]
    original = teach(examples)
    with TemporaryDirectory(prefix="f1-hybrid-") as directory:
        parent = Path(directory)
        counterexample = specimen(
            parent / "development" / "resident-metabolism-v1", *DEVELOPMENT
        )
        assert predict(original, counterexample[0]) is True
        assert counterexample[1] is False
        revised = teach([*examples, counterexample])
        assert set(revised) - set(original) == {"integridad_sqlite"}
        outcomes = []
        for index, (fault, expected) in enumerate(TRANSFER):
            root = parent / str(index) / "resident-metabolism-v1"
            facts, reference = specimen(root, fault, expected)
            candidate = predict(revised, facts)
            # A learned rule may reject or recommend inspection. It cannot
            # override canonical evidence or grant any execution authority.
            guarded = candidate and reference
            outcomes.append(
                {
                    "case": fault,
                    "expected": expected,
                    "initial": predict(original, facts),
                    "revised": candidate,
                    "guarded": guarded,
                    "projection_available": bool(facts),
                }
            )
        scores = {}
        for key in ("initial", "revised", "guarded"):
            scores[key] = {
                "correct": sum(row[key] is row["expected"] for row in outcomes),
                "false_accepts": sum(
                    row[key] and not row["expected"] for row in outcomes
                ),
                "total": len(outcomes),
            }
        assert scores["revised"]["correct"] > scores["initial"]["correct"]
        assert scores["revised"]["false_accepts"] > 0
        assert scores["guarded"]["false_accepts"] == 0
        assert scores["guarded"]["correct"] == len(outcomes)
        return {
            "status": "PASS",
            "scope": "isolated_hybrid_procedural_experiment",
            "source_contract_sha256": source["contract_sha256"],
            "initial_rule": original,
            "revised_rule": revised,
            "development_counterexample": DEVELOPMENT[0],
            "scores": scores,
            "outcomes": outcomes,
            "model_calls": 0,
            "guard_is_canonical_reference": True,
            "guarded_score_is_not_independent_learning": True,
            "weights_updated": False,
            "production": False,
            "promotion_allowed": False,
        }


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if path.stat().st_size > 1048576:
        raise ValueError("source size")
    print(json.dumps(run(json.loads(path.read_text())), sort_keys=True))
