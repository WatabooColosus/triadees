"""Real process boundaries for the canonical Qualia continuity engine."""

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from textwrap import dedent

from triade.db import sqlite3

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = dedent(
    """
    import json
    import sys

    from triade.core.crystal import Crystal
    from triade.qualia.bus import QualiaBus
    from triade.qualia.contracts import NeuronExperience

    db, stage, parent = sys.argv[1:]
    bus = QualiaBus(db_path=db)
    if stage in ("first", "second"):
        experience = NeuronExperience(
            run_id="run-" + stage,
            observation="synthetic-observation-" + stage,
            source_type="neuron",
            confidence=0.0,
        )
        packet = bus.publish_qualia_packet(
            experience,
            parent_packet_id=parent,
            parent_run_id="run-first" if parent else "",
            ingest_learning=False,
        )
        crystal = Crystal().regulate_from_packet(packet)
        print(json.dumps({
            "id": packet.id,
            "phi_memory": crystal.ethics_vector["phi_memory"],
            "crystal_chain_depth": crystal.ethics_vector["chain_depth"],
            "meaning": packet.meaning.to_dict(),
            "chain": packet.continuity.to_dict(),
            "experience_id": experience.id,
        }))
    else:
        child = bus.continuity.get_history(packet_id=parent)[0]
        print(json.dumps({
            "child": child,
            "history": bus.continuity.get_history(chain_id=child["chain_id"]),
            "bridges": bus.continuity.detect_session_bridges("run-first"),
            "storage": bus.store.list_storage_packets(run_id="run-second"),
        }))
    """
)


def run_process(db, stage, parent=""):
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(db), stage, parent],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_qualia_recovers_across_three_interpreters(tmp_path):
    db = tmp_path / "experience.db"
    first = run_process(db, "first")
    second = run_process(db, "second", first["id"])
    third = run_process(db, "read", second["id"])
    assert first["chain"]["depth"] == 1
    assert first["phi_memory"] == second["phi_memory"] == 0.62
    assert first["crystal_chain_depth"] == 1
    assert second["crystal_chain_depth"] == 2
    assert "identity_alignment" in second["meaning"]
    assert second["chain"]["depth"] == 2
    assert second["chain"]["chain_id"] == first["chain"]["chain_id"]
    assert second["chain"]["bridged_sessions"] == 1
    assert [row["packet_id"] for row in third["history"]] == [
        second["id"],
        first["id"],
    ]
    assert third["child"]["parent_packet_id"] == first["id"]
    assert (
        third["child"]["summary_hash"]
        == sha256(b"synthetic-observation-second").hexdigest()
    )
    assert third["bridges"][0]["child_packet"] == second["id"]
    assert third["storage"][0]["experience_id"] == second["experience_id"]
    assert third["storage"][0]["promotion_status"] == "candidate"
    assert third["storage"][0]["verification_status"] == "unverified"
    with sqlite3.connect(db) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert (
            conn.execute("SELECT COUNT(*) FROM experience_continuity").fetchone()[0]
            == 2
        )
        assert (
            conn.execute("SELECT COUNT(*) FROM qualia_experiences").fetchone()[0] == 2
        )
