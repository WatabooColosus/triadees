"""Evaluate an archived rule under Central and Safety, with no execution authority."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from f1_resident_hybrid_review import predict
from f1_resident_rule_bodega import SCOPE, digest, file_sha, recover
from f1_resident_rule_transfer import specimen

from triade.constitution.autonomy import AutonomyClass, authorize_operation
from triade.core.central import Central
from triade.core.contracts import InputPacket, MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.core.safety import Safety

SOURCE_SHA = "16dd1f1f598919a99fef70db0c1beac855276fb7ac3fe543ed1a22bd182c6b19"
CASES = (
    (),
    (),
    ("wrong_worker",),
    ("wrong_payload_hash", "wrong_cycle"),
    ("changed_stderr", "wrong_generation"),
    ("wrong_central", "wrong_reference"),
)


def review(root, report, anchor, facts, *, scope, permitted):
    blocked = {
        "status": "BLOCKED",
        "execution_authorized": False,
        "promotion_allowed": False,
        "production": False,
    }
    decision = authorize_operation("use_knowledge_experimental")
    if (
        scope != SCOPE
        or permitted is not True
        or not decision.allowed
        or decision.autonomy_class is not AutonomyClass.AUTO_EXPERIMENTAL
        or digest(report) != SOURCE_SHA
    ):
        return blocked
    recovered = recover(root, report, anchor, scope=scope, permitted=permitted)
    if recovered["status"] != "CANDIDATE_REVIEW":
        return blocked
    body = recovered["candidate"]
    rule = body["rule"]
    if set(facts) != set(rule) or any(type(v) is not bool for v in facts.values()):
        return blocked
    packet = InputPacket(
        "Evaluar una regla procedimental en un laboratorio aislado.",
        source="trusted_education_lab",
        context={
            "scope": scope,
            "source_sha256": body["source_sha256"],
            "rule_sha256": body["rule_sha256"],
            "storage_id": recovered["storage_id"],
            "facts_sha256": digest(facts),
        },
    )
    signals = SignalPacket(packet.run_id, "maintenance", "neutral", "low", "low")
    memory = MemoryPacket(packet.run_id)
    crystal = Crystal().regulate(signals, memory)
    plan = Central(model_client=None).plan(packet, signals, memory, crystal)
    safety = Safety().review(signals, plan, crystal, memory)
    if (
        plan.run_id != packet.run_id
        or safety.run_id != packet.run_id
        or plan.tools
        or safety.status != "approved"
        or safety.human_approval_required
        or file_sha(root / "candidate.sqlite3") != anchor["archive_sha256"]
    ):
        return blocked
    return {
        **blocked,
        "status": "REVIEWED",
        "central_run_id": packet.run_id,
        "safety": safety.status,
        "candidate_decision": predict(rule, facts),
        "facts_sha256": digest(facts),
        "rule_sha256": body["rule_sha256"],
        "storage_id": recovered["storage_id"],
        "limitations": body["limitations"],
        "requires_canonical_verification": True,
        "semantic_influence_allowed": False,
    }


def run(root, report, anchor):
    if digest(report) != SOURCE_SHA:
        raise ValueError("source mismatch")
    args = {"scope": SCOPE, "permitted": True}
    before = file_sha(root / "candidate.sqlite3")
    outcomes = []
    with TemporaryDirectory(prefix="f1-central-rule-") as tmp:
        for index, faults in enumerate(CASES):
            facts, reference = specimen(
                Path(tmp) / str(index) / "resident-metabolism-v1", faults
            )
            result = review(root, report, anchor, facts, **args)
            assert result["status"] == "REVIEWED", result
            assert result["execution_authorized"] is False
            assert result["promotion_allowed"] is False
            assert result["requires_canonical_verification"] is True
            outcomes.append(
                {
                    **result,
                    "case": index,
                    "faults": faults,
                    "reference": reference,
                    "guarded": result["candidate_decision"] and reference,
                }
            )
            if index == 0:
                for patch in (
                    {"scope": "ordinary_chat"},
                    {"permitted": False},
                ):
                    denied = review(root, report, anchor, facts, **{**args, **patch})
                    assert denied["status"] == "BLOCKED"
                    assert "candidate_decision" not in denied
                for invalid in ({}, {**facts, "extra": True}):
                    assert review(root, report, anchor, invalid, **args)["status"] == (
                        "BLOCKED"
                    )
    assert len({row["central_run_id"] for row in outcomes}) == len(CASES)
    assert all(row["guarded"] is row["reference"] for row in outcomes)
    assert (
        sum(row["candidate_decision"] and not row["reference"] for row in outcomes) == 2
    )
    assert before == file_sha(root / "candidate.sqlite3") == anchor["archive_sha256"]
    return {
        "status": "PASS",
        "scope": "isolated_central_procedural_review",
        "outcomes": outcomes,
        "source_unchanged": True,
        "candidate_false_accepts": 2,
        "guarded_false_accepts": 0,
        "guarded_score_is_not_independent_learning": True,
        "denials": 4,
        "model_calls": 0,
        "execution_authorized": False,
        "promotion_allowed": False,
        "production": False,
    }


if __name__ == "__main__":
    root, report = map(Path, sys.argv[1:])
    print(
        json.dumps(
            run(
                root,
                json.loads(report.read_text()),
                json.loads((root / "anchor.json").read_text()),
            ),
            sort_keys=True,
        )
    )
