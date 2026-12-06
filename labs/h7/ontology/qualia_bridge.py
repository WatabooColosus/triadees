"""Experimental bridge to the existing QualiaBus, restricted to lab fixtures."""

import hashlib
import itertools
import re
import subprocess
from pathlib import Path

from triade.qualia import NeuronExperience, QualiaBus

ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z", re.ASCII)


def validate_packet(packet, graph, executable):
    if (
        not isinstance(packet, dict)
        or packet.get("schema") != "TRIADE_ONTOLOGY_EVIDENCE_V1"
    ):
        raise ValueError("schema")
    for key, expected in (
        ("fixture_only", True),
        ("external_truth_verified", False),
        ("qualia_wired", False),
        ("production", False),
    ):
        if packet.get(key) is not expected:
            raise ValueError("scope")
    query = packet.get("query")
    if not isinstance(query, dict):
        raise TypeError("query")
    subject, target = query.get("individual"), query.get("class")
    if not all(isinstance(x, str) and ID.fullmatch(x) for x in (subject, target)):
        raise ValueError("query identifiers")
    if not isinstance(graph, bytes) or len(graph) > 32768:
        raise ValueError("graph size")
    # Private snapshot: the bytes independently checked are the bytes queried.
    import tempfile

    with tempfile.TemporaryDirectory(prefix="triade-ontology-") as tmp:
        snapshot = Path(tmp) / "graph.tsv"
        snapshot.write_bytes(graph)
        proc = subprocess.run(
            [str(Path(executable).resolve()), str(snapshot), subject, target],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
    fields = proc.stdout.strip().split()
    if not fields or fields[0] != "ENTAILED" or packet.get("status") != "ENTAILED":
        raise ValueError("not entailed")
    rows = {}
    for line in graph.decode("ascii").splitlines():
        rel, a, b, key = line.split()
        if key in rows:
            raise ValueError("duplicate evidence")
        rows[key] = {"id": key, "relation": rel, "subject": a, "object": b}
    ids = fields[1:]
    if not 1 <= len(ids) <= 64 or any(i not in rows for i in ids):
        raise ValueError("proof ids")
    proof = [rows[i] for i in ids]
    if packet.get("proof") != proof:
        raise ValueError("proof mismatch")
    if proof[0]["relation"] != "INSTANCE_OF" or proof[0]["subject"] != subject:
        raise ValueError("proof origin")
    if any(r["relation"] != "IS_A" for r in proof[1:]):
        raise ValueError("proof relation")
    if (
        any(a["object"] != b["subject"] for a, b in itertools.pairwise(proof))
        or proof[-1]["object"] != target
    ):
        raise ValueError("proof chain")
    digest = hashlib.sha256(graph).hexdigest()
    return subject, target, ids, digest


def publish_fixture(packet, graph, executable, lab_dir):
    subject, target, ids, digest = validate_packet(packet, graph, executable)
    root = Path(lab_dir).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("lab directory")
    # Require a new private directory/database for every publication.
    db = root / "qualia-ontology-lab.sqlite"
    if db.exists() or db.is_symlink():
        raise ValueError("database already exists")
    experience = NeuronExperience(
        run_id="h7-ontology-fixture",
        neuron_id="ontology-lab",
        neuron_type="experimental_neuron",
        mission="Validate fixture entailment only",
        source="h7_ontology",
        source_type="ontology_fixture",
        observation="Entailment independently replayed on a synthetic graph; external truth not verified.",
        extracted_pattern=f"{subject} INSTANCE_OF {target}",
        proposed_learning="",
        confidence=0.60,
        risk="medium",
        usefulness=0.60,
        evidence_refs=[f"sha256:{digest}"] + [f"ontology:{digest}:{i}" for i in ids],
    )
    bus = QualiaBus(db_path=db)
    result = bus.publish_experience(experience, ingest_learning=False)
    central = result["bundle"]["central_packet"]
    storage = result["bundle"]["storage_packet"]
    if (
        result["status"] != "ok"
        or result["learning"] is not None
        or central["status"] != "hypothesis"
        or central["validation_need"] != "verify_before_use"
        or storage["promotion_status"] != "candidate"
        or storage["verification_status"] != "unverified"
    ):
        raise RuntimeError("unexpected Qualia policy")
    return {
        "experience_id": experience.id,
        "run_id": experience.run_id,
        "central": central,
        "storage": storage,
        "learning_ingested": False,
        "external_truth_verified": False,
        "production": False,
    }
