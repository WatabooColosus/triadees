"""Bounded hybrid reasoning fixture: ontology truth and neural text are separate."""

import hashlib
import re
import subprocess
from pathlib import Path

IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,64}\Z", re.ASCII)


def parse_tokens(raw, limit=16):
    if not 1 <= limit <= 32 or len(raw) > 70000:
        raise ValueError("output bounds")
    lines = raw.decode("ascii").splitlines()
    if len(lines) < 3 or lines[0] != "TRIADE_GENERATION_V1":
        raise ValueError("schema")
    tokens, pieces = [], []
    for line in lines[1:-1]:
        m = re.fullmatch(r"TOKEN ([0-9]{1,10}) (-|[0-9a-f]{2,2048})", line)
        if not m or int(m[1]) > 4294967295 or len(tokens) >= limit:
            raise ValueError("token")
        tokens.append(int(m[1]))
        pieces.append(b"" if m[2] == "-" else bytes.fromhex(m[2]))
    if not tokens or lines[-1] != f"END {len(tokens)}":
        raise ValueError("count")
    text = b"".join(pieces).decode("utf-8")
    if not text.strip():
        raise ValueError("empty")
    return tokens, text


def context_from_recall(recall, subject, target, digest, proof_ids):
    if not all(
        isinstance(x, str) and IDENTIFIER.fullmatch(x)
        for x in (subject, target, *proof_ids)
    ):
        raise ValueError("identifiers")
    if not re.fullmatch(r"[a-f0-9]{64}", digest) or not 1 <= len(proof_ids) <= 64:
        raise ValueError("proof bounds")
    if recall.get("status") != "ok":
        raise ValueError("recall unavailable")
    expected_claim = f"{subject} INSTANCE_OF {target}"
    expected_refs = [f"sha256:{digest}"] + [f"ontology:{digest}:{i}" for i in proof_ids]
    matches = [
        p
        for p in recall.get("central_knowledge_packets", [])
        if p.get("claim") == expected_claim
        and p.get("status") == "hypothesis"
        and p.get("validation_need") == "verify_before_use"
        and p.get("evidence_refs") == expected_refs
    ]
    if len(matches) != 1:
        raise ValueError("unmatched context")
    return f"Within a fictional example, {subject} is a {target}. Once upon a time,"


def generate(worker, model, prompt):
    if not isinstance(prompt, str) or not 1 <= len(prompt.encode("utf-8")) <= 512:
        raise ValueError("prompt size")
    p = subprocess.run(
        [str(Path(worker).resolve()), str(Path(model).resolve()), prompt, "16"],
        capture_output=True,
        check=True,
        timeout=20,
    )
    tokens, text = parse_tokens(p.stdout)
    return {
        "token_ids": tokens,
        "text": text,
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "status": "UNVERIFIED_MODEL_TEXT",
    }


def hybrid_query(ontology, graph_path, subject, target, recall, worker, model):
    if not all(
        isinstance(x, str) and IDENTIFIER.fullmatch(x) for x in (subject, target)
    ):
        raise ValueError("query")
    graph = Path(graph_path).read_bytes()
    if len(graph) > 32768:
        raise ValueError("graph size")
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        snapshot = Path(d) / "graph.tsv"
        snapshot.write_bytes(graph)
        result = subprocess.run(
            [str(Path(ontology).resolve()), str(snapshot), subject, target],
            capture_output=True,
            check=True,
            timeout=5,
            text=True,
        )
    fields = result.stdout.strip().split()
    if fields == ["UNKNOWN"]:
        return {
            "status": "UNKNOWN",
            "neural_called": False,
            "external_truth_verified": False,
            "production": False,
        }
    if not fields or fields[0] != "ENTAILED":
        raise ValueError("ontology output")
    ids = fields[1:]
    digest = hashlib.sha256(graph).hexdigest()
    prompt = context_from_recall(recall, subject, target, digest, ids)
    generated = generate(worker, model, prompt)
    return {
        "status": "ENTAILED_IN_FIXTURE",
        "claim": f"{subject} INSTANCE_OF {target}",
        "graph_sha256": digest,
        "proof_ids": ids,
        "neural_called": True,
        "model": generated,
        "external_truth_verified": False,
        "stable_promotion": False,
        "production": False,
    }
