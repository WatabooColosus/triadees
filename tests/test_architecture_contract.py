from typing import Any, cast

from triade.core.architecture_contract import (
    architecture_snapshot,
    learning_route,
    review_experience,
)


def test_exact_triad_and_internal_crystal():
    s = architecture_snapshot()
    assert s["core"] == ["central", "hypothalamus", "bodega"]
    assert "crystal" in s["layers"]["identity"]
    assert "crystal" not in s["core"]
    assert s["runtime_certified"] is False


def test_neurons_and_ontology_ownership():
    s = architecture_snapshot()
    assert s["internal"]["central"] == ["creator", "trainer", "educator"]
    assert "qualia" in s["internal"]["hypothalamus"]
    assert s["internal"]["qualia"] == ["ontology"]
    assert ["ontology", "qualia"] in s["links"]
    assert ["crystal", "qualia"] in s["links"]


def test_bidirectional_cores_and_external_layers():
    s = architecture_snapshot()
    for a in s["core"]:
        for b in s["core"]:
            if a != b:
                assert [a, b] in s["links"]
    assert "scheduler" in s["layers"]["regulation"]
    assert "gpu" in s["layers"]["hardware"]
    assert "models" in s["layers"]["software"]


def test_snapshot_is_independent():
    a = architecture_snapshot()
    a["core"].clear()
    assert len(architecture_snapshot()["core"]) == 3


def test_evidence_does_not_promote_identity():
    assert (
        review_experience(evidence=["run:1"], verified=True, contradictions=[])
        == "candidate_for_governed_review"
    )
    for evidence, verified, contradictions in [
        ([], True, []),
        ([" "], True, []),
        (["run:1"], False, []),
        (["run:1"], True, ["conflict"]),
        (["run:1"], False, ["conflict"]),
        (["run:1"], cast(Any, 1), []),
    ]:
        assert (
            review_experience(
                evidence=evidence, verified=verified, contradictions=contradictions
            )
            == "blocked"
        )


def test_learning_route_from_hypothalamus():
    result = learning_route(
        run_id="r", need="learn a skill", evidence_refs=["r:1"], reuse_capability=False
    )
    assert result["steps"][:5] == [
        "hypothalamus",
        "central",
        "creator",
        "trainer",
        "educator",
    ]
    assert result["steps"][-1] == "hypothalamus"
    assert result["execution_authorized"] is False
    assert result["promotion_allowed"] is False


def test_learning_route_reuses_capability():
    result = learning_route(
        run_id="r", need="review skill", evidence_refs=["r:1"], reuse_capability=True
    )
    assert "creator" not in result["steps"]
    assert "reuse_capability" in result["steps"]


def test_learning_route_without_evidence():
    result = learning_route(
        run_id="r", need="learn a skill", evidence_refs=[], reuse_capability=False
    )
    assert result["status"] == "needs_evidence"
    assert result["steps"] == []
    assert result["execution_authorized"] is False
