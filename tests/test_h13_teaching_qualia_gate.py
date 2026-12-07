"""Exercise the Qualia teaching gate with synthetic receipts only."""

import importlib
from pathlib import Path

import pytest

MOBILE = Path(__file__).resolve().parents[1] / "android-os-cognition"


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(MOBILE))
    return (
        importlib.import_module("teaching_receipt"),
        importlib.import_module("teaching_qualia_gate"),
    )


def publish(tmp_path, contract, *, mode="improved"):
    expected = {case[0]: case[2] for case in contract.CASES}
    rows = []
    for case, condition in contract.schedule():
        answer = expected[case] if condition == "candidate" else "DESCONOCIDO"
        if mode == "neutral":
            answer = expected[case]
        if mode == "regressed" and case == "n2" and condition == "candidate":
            answer = "NORI"
        rows.append({"case": case, "condition": condition, "actual": answer})
    path = tmp_path / "receipt.json"
    sha = contract.persist(path, contract.build_receipt(7, rows))
    return path, sha


def test_positive_remains_hypothesis(tmp_path, modules):
    contract, gate = modules
    path, sha = publish(tmp_path, contract)
    result = gate.route_receipt(path, expected_sha=sha, candidate_id=7)
    assert result["status"] == "HYPOTHESIS_ONLY"
    bundle = result["bundle"]
    assert bundle["experience"]["evidence_refs"] == ["sha256:" + sha]
    assert bundle["central_packet"]["status"] == "hypothesis"
    assert bundle["central_packet"]["validation_need"] == "verify_before_use"
    assert bundle["storage_packet"]["promotion_status"] == "candidate"
    assert bundle["learning_candidate"] is None
    assert result["native_provenance_verified"] is False
    assert result["production_activated"] is False
    assert result["competence_certified"] is False
    assert set(p.name for p in tmp_path.iterdir()) == {
        "receipt.json",
        "receipt.json.reserved",
    }


@pytest.mark.parametrize("mode", ["neutral", "regressed"])
def test_nonpositive_audit_only(tmp_path, modules, mode):
    contract, gate = modules
    path, sha = publish(tmp_path, contract, mode=mode)
    result = gate.route_receipt(path, expected_sha=sha, candidate_id=7)
    assert result["status"] == "AUDIT_ONLY"
    assert result["decision"] == mode
    assert result["bundle"] is None


def test_identity_and_tamper_denied(tmp_path, modules):
    contract, gate = modules
    path, sha = publish(tmp_path, contract)
    with pytest.raises(ValueError):
        gate.route_receipt(path, expected_sha=sha, candidate_id=8)
    path.write_bytes(b"altered")
    with pytest.raises(ValueError):
        gate.route_receipt(path, expected_sha=sha, candidate_id=7)
