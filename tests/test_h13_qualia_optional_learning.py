"""Qualia can operate without the desktop learning package."""

import subprocess
import sys
from pathlib import Path

import pytest

from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience
from triade.qualia.publication_journal import recover_publications


def test_no_desktop_learning_import_in_fresh_process(tmp_path: Path):
    root = Path(__file__).resolve().parents[1]
    script = """
import importlib.abc
import sys

sys.path.insert(0, sys.argv[1])

class BlockLearning(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'triade.learning' or fullname.startswith('triade.learning.'):
            raise AssertionError('desktop learning imported: ' + fullname)

sys.meta_path.insert(0, BlockLearning())
from triade.qualia.bus import QualiaBus
from triade.qualia.contracts import NeuronExperience
from triade.qualia.publication_journal import recover_publications

bus = QualiaBus(sys.argv[2], allow_default_learning_pipeline=False)
packet = bus.publish_qualia_packet(
    NeuronExperience(run_id='r1', proposed_learning='candidate lesson'),
    defer_learning=True,
)
assert recover_publications(sys.argv[2], run_id='r1')[0]['packet']['id'] == packet.id
assert not any(n.startswith('triade.learning') for n in sys.modules)
"""
    subprocess.run(
        [sys.executable, "-c", script, str(root), str(tmp_path / "isolated.db")],
        check=True,
        timeout=20,
    )


@pytest.mark.parametrize("method", ["publish_experience", "publish_qualia_packet"])
def test_unavailable_immediate_learning_rejects_before_publication(tmp_path, method):
    bus = QualiaBus(tmp_path / "isolated.db", allow_default_learning_pipeline=False)
    experience = NeuronExperience(run_id="r1", proposed_learning="candidate lesson")
    before = bus.store.counts("r1")
    with pytest.raises(RuntimeError, match="learning backend unavailable"):
        getattr(bus, method)(experience)
    assert bus.store.counts("r1") == before
    assert bus.continuity.get_history() == []


def test_no_learning_intent_is_allowed(tmp_path):
    bus = QualiaBus(tmp_path / "isolated.db", allow_default_learning_pipeline=False)
    result = bus.publish_experience(NeuronExperience(run_id="r1"))
    assert result["learning"] is None
    packet = bus.publish_qualia_packet(
        NeuronExperience(run_id="r2", proposed_learning="candidate lesson"),
        ingest_learning=False,
    )
    assert packet.run_id == "r2"


def test_policy_must_be_explicit_boolean(tmp_path):
    with pytest.raises(TypeError):
        QualiaBus(tmp_path / "isolated.db", allow_default_learning_pipeline=None)
