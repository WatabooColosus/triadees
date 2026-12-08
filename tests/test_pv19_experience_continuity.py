"""Persistent continuity anchors are not proof of learning or stable identity."""

import pytest

from triade.qualia.continuity import ContinuityEngine


def test_reopened_chain_preserves_depth_and_bridges(tmp_path):
    db = tmp_path / "continuity.db"
    first = ContinuityEngine(db)
    first.anchor(packet_id="a", run_id="r1", chain_id="chain", summary_hash="a")
    second = ContinuityEngine(db)
    chain = second.build_chain(
        packet_id="b", parent_packet_id="a", parent_run_id="r1", run_id="r2"
    )
    assert chain["chain_id"] == "chain"
    assert chain["depth"] == 2
    assert chain["bridged_sessions"] == 1
    second.anchor(
        packet_id="b", run_id="r2", chain_id="chain", parent_packet_id="a"
    )
    third = ContinuityEngine(db)
    third.anchor(
        packet_id="c", run_id="r2", chain_id="chain", parent_packet_id="b"
    )
    fourth = ContinuityEngine(db)
    assert fourth.chain_length("chain") == 3
    assert [row["depth"] for row in fourth.get_history(chain_id="chain")] == [3, 2, 1]
    assert fourth.get_history(packet_id="c")[0]["bridged_sessions"] == 1
    assert fourth.detect_session_bridges("r1")[0]["child_packet"] == "b"


def test_invalid_links_do_not_replace_history(tmp_path):
    engine = ContinuityEngine(tmp_path / "continuity.db")
    engine.anchor(packet_id="a", run_id="r1", chain_id="chain")
    with pytest.raises(ValueError, match="duplicate"):
        engine.anchor(packet_id="a", run_id="r2", chain_id="chain")
    with pytest.raises(ValueError, match="missing"):
        engine.anchor(
            packet_id="b", run_id="r2", chain_id="chain", parent_packet_id="missing"
        )
    with pytest.raises(ValueError, match="mismatch"):
        engine.anchor(
            packet_id="b", run_id="r2", chain_id="other", parent_packet_id="a"
        )
    with pytest.raises(ValueError, match="parent run mismatch"):
        engine.build_chain(
            packet_id="b", parent_packet_id="a", parent_run_id="r2", run_id="r3"
        )
    assert engine.chain_length("chain") == 1
    assert engine.get_history(packet_id="a")[0]["run_id"] == "r1"
