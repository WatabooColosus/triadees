"""Isolated #220 regression using the original QualiaBus and Crystal."""

import subprocess
import sys
from pathlib import Path

import pytest

from triade.core.contracts import MemoryPacket, SignalPacket
from triade.core.crystal import Crystal
from triade.db import sqlite3
from triade.qualia.bus import QualiaBus
from triade.qualia.continuity import ContinuityEngine
from triade.qualia.contracts import NeuronExperience


def test_original_bus_packet_and_crystal(tmp_path: Path) -> None:
    db = tmp_path / "synthetic.db"
    bus = QualiaBus(db_path=db)
    packet = bus.publish_qualia_packet(
        NeuronExperience(
            run_id="run-1",
            observation="synthetic observation",
            confidence=0.7,
            evidence_refs=["synthetic:evidence"],
        ),
        ingest_learning=False,
    )
    signal = SignalPacket(
        run_id="run-1",
        intent="observe",
        tone="constructive",
        urgency="low",
        risk="low",
        pv7={
            key: 0.7
            for key in (
                "humildad",
                "generosidad",
                "respeto",
                "paciencia",
                "templanza",
                "caridad",
                "diligencia",
            )
        },
    )
    memory = MemoryPacket(run_id="run-1", confidence=0.6)
    crystal = Crystal()
    result = crystal.regulate_from_packet(
        packet, hypothalamus_signal=signal, memory=memory
    )
    baseline = crystal.regulate(signal, memory)
    assert result.q_crystal == baseline.q_crystal
    assert result.ethics_vector == baseline.ethics_vector
    assert result.stability == baseline.stability
    assert result.intensity == baseline.intensity
    assert "Qualia candidate only; evidence not independently verified." in (
        result.regulation_notes
    )
    with pytest.raises(ValueError):
        crystal.regulate_from_packet(packet)
    with pytest.raises(ValueError):
        crystal.regulate_from_packet(
            packet,
            hypothalamus_signal=signal,
            memory=MemoryPacket(run_id="foreign", confidence=0.6),
        )
    packet.evidence.contradictions_found.append("synthetic conflict")
    with pytest.raises(ValueError):
        crystal.regulate_from_packet(packet, hypothalamus_signal=signal, memory=memory)
    packet.evidence.contradictions_found.clear()
    packet.fragmentation.drift_detected = True
    with pytest.raises(ValueError):
        crystal.regulate_from_packet(packet, hypothalamus_signal=signal, memory=memory)
    packet.fragmentation.drift_detected = False
    packet.metadata["state"]["run_id"] = "foreign"
    with pytest.raises(ValueError):
        crystal.regulate_from_packet(packet, hypothalamus_signal=signal, memory=memory)
    packet.metadata["state"]["run_id"] = packet.run_id
    packet.metadata["signal"]["confidence"] = float("nan")
    with pytest.raises(ValueError):
        crystal.regulate_from_packet(packet, hypothalamus_signal=signal, memory=memory)
    packet.metadata["signal"]["confidence"] = 0.7
    packet.evidence.sources.clear()
    with pytest.raises(ValueError):
        crystal.regulate_from_packet(packet, hypothalamus_signal=signal, memory=memory)


def test_restart_and_parent_validation(tmp_path: Path) -> None:
    db = tmp_path / "anchors.db"
    first = ContinuityEngine(db)
    first.anchor(packet_id="a", run_id="r1", chain_id="c")
    reopened = ContinuityEngine(db)
    assert reopened.chain_length("c") == 1
    for parent, run, chain in [
        ("missing", "r1", "c"),
        ("a", "wrong", "c"),
        ("a", "r1", "foreign"),
    ]:
        with pytest.raises(ValueError):
            reopened.anchor(
                packet_id="b",
                run_id="r2",
                chain_id=chain,
                parent_packet_id=parent,
                parent_run_id=run,
            )
    with pytest.raises(ValueError):
        reopened.anchor(
            packet_id="a",
            run_id="r1",
            chain_id="c",
            parent_packet_id="a",
            parent_run_id="r1",
        )
    second = reopened.anchor(
        packet_id="b",
        run_id="r2",
        chain_id="c",
        parent_packet_id="a",
        parent_run_id="r1",
    )
    assert second.depth == 2 and second.bridged_sessions == 1
    again = ContinuityEngine(db)
    assert again.chain_length("c") == 2
    assert again.get_history(chain_id="c")[0]["packet_id"] == "b"
    assert again.detect_session_bridges("r1")[0]["child_packet"] == "b"


def test_actual_process_restart(tmp_path: Path) -> None:
    db = tmp_path / "cross-process.db"
    source_root = Path(__file__).resolve().parents[1]
    script = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "from triade.qualia.continuity import ContinuityEngine; "
        "ContinuityEngine(sys.argv[2]).anchor("
        "packet_id='p', run_id='r1', chain_id='c')"
    )
    subprocess.run(
        [sys.executable, "-c", script, str(source_root), str(db)],
        check=True,
        timeout=30,
    )
    reopened = ContinuityEngine(db)
    assert reopened.get_history(packet_id="p")[0]["run_id"] == "r1"
    child = reopened.anchor(
        packet_id="q",
        run_id="r2",
        chain_id="c",
        parent_packet_id="p",
        parent_run_id="r1",
    )
    assert child.depth == 2
    assert child.bridged_sessions == 1


def test_corrupted_ancestry_is_rejected(tmp_path: Path) -> None:
    db = tmp_path / "corrupt.db"
    engine = ContinuityEngine(db)
    engine.anchor(packet_id="a", run_id="r1", chain_id="c")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE experience_continuity SET parent_packet_id = 'a' "
            "WHERE packet_id = 'a'"
        )
    with pytest.raises(ValueError):
        engine.anchor(
            packet_id="b",
            run_id="r2",
            chain_id="c",
            parent_packet_id="a",
            parent_run_id="r1",
        )


def test_write_failure_is_visible(tmp_path: Path) -> None:
    db = tmp_path / "anchors.db"
    engine = ContinuityEngine(db)
    with sqlite3.connect(db) as conn:
        conn.execute("DROP TABLE experience_continuity")
    with pytest.raises(sqlite3.Error):
        engine.anchor(packet_id="a", run_id="r1", chain_id="c")
    assert ContinuityEngine(db).chain_length("c") == 0
