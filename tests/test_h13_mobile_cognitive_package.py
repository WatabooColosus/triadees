"""Build the actual opt-in mobile subset and exercise it outside the checkout."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGER = ROOT / "android-os-cognition/package_mobile.py"


@pytest.fixture
def mobile(tmp_path):
    target = tmp_path / "package"
    subprocess.run(
        [sys.executable, str(PACKAGER), str(ROOT), str(target), "--h14-cognitive"],
        check=True,
        timeout=30,
    )
    return target


def test_manifest_and_no_desktop_learning(mobile):
    manifest = json.loads((mobile / "mobile_sources.json").read_text(encoding="utf-8"))
    for name, entry in manifest.items():
        assert hashlib.sha256((mobile / name).read_bytes()).hexdigest() == entry[
            "packaged_sha256"
        ]
    assert not (mobile / "triade/learning").exists()
    assert not (mobile / "triade/models/ollama_client.py").exists()
    assert "triade/memory/migrations/005_triade_os.sql" in manifest


def test_isolated_packaged_qualia_cycle(mobile, tmp_path):
    script = """
import sys
from pathlib import Path
from dataclasses import replace

package = Path(sys.argv[1])
sys.path.insert(0, str(package))
from triade.db import sqlite3
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience
from triade.qualia.publication_journal import recover_publications
from triade.qualia.ontology_context import project_ontology
from triade.qualia.historical_contrast import contrast_history
from triade.hypothalamus.evidence_profile import propose_evidence_profile

db = Path(sys.argv[2])
bus = QualiaBus(db, allow_default_learning_pipeline=False)
old = NeuronExperience(
    run_id="r1", mission="synthetic", source="test",
    observation="old", created_at="2026-12-01T00:00:00+00:00",
    evidence_refs=["declared:old"],
)
first = bus.publish_qualia_packet(old, ingest_learning=False)
current = replace(
    old, id="current", run_id="r2", observation="new",
    created_at="2026-12-02T00:00:00+00:00",
    proposed_learning="candidate lesson",
)
packet = bus.publish_qualia_packet(
    current, parent_packet_id=first.id, parent_run_id="r1", defer_learning=True,
)
assert packet.continuity.depth == 2
assert recover_publications(db, run_id="r2")[0]["packet"]["id"] == packet.id
with sqlite3.connect(db) as conn:
    conn.executescript((package / "triade/memory/migrations/005_triade_os.sql").read_text())
    node = conn.execute(
        "INSERT INTO kg_nodes(node_type,content,domain,created_at) VALUES(?,?,?,?)",
        ("hypothesis", "candidate only", "synthetic", current.created_at),
    ).lastrowid
ontology = project_ontology(db, packet=packet, domain="synthetic", node_ids=[node])
history = contrast_history(
    db, current_run_id="r2", current_experience_id=current.id,
    history=[("r1", old.id)],
)
profile = propose_evidence_profile(
    packet=packet, ontology=ontology, history=history,
    humility=.5, patience=.5, diligence=.5, load=.2, risk="low",
)
assert profile["verified"] is False
assert profile["execution_authorized"] is False
assert profile["promotion_allowed"] is False
assert not any(n.startswith("triade.learning") for n in sys.modules)
assert not any(n.startswith("triade.models.ollama") for n in sys.modules)
for name, module in list(sys.modules.items()):
    if name == "triade" or name.startswith("triade."):
        assert Path(module.__file__).resolve().is_relative_to(package), name
"""
    subprocess.run(
        [sys.executable, "-I", "-S", "-c", script, str(mobile), str(tmp_path / "lab.db")],
        cwd=tmp_path,
        check=True,
        timeout=30,
    )


def test_h14_package_refuses_nonempty_target(tmp_path):
    target = tmp_path / "dirty"
    target.mkdir()
    (target / "sentinel").write_text("keep", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(PACKAGER), str(ROOT), str(target), "--h14-cognitive"],
        capture_output=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert (target / "sentinel").read_text(encoding="utf-8") == "keep"
