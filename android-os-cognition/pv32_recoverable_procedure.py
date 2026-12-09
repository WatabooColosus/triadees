"""PV32.6: recover a bounded procedure from a canonical candidate graph."""

import json
import sys

from pv31_independent_review import digest
from pv31_integral_review import _load
from pv32_adaptive_formation import prepare
from pv32_ontology_capability import build
from pv32_specialized_creator import evaluate_case, propose

OPERATIONS = (
    "normalize_case_and_accents",
    "normalize_punctuation_and_whitespace",
    "compare_complete_token_sequences",
)
MAX_RECORD_BYTES = 16384


def compile_procedure(curriculum, transfer, source_commit):
    graph = build(curriculum, transfer, source_commit)
    if graph["status"] != "candidate_graph_ready":
        return {"status": "deferred", "execution_authorized": False}
    formation = prepare(curriculum, transfer, source_commit)
    candidate = propose(curriculum, transfer, source_commit)
    method = next(
        row for row in formation["methods"] if row["method"] == "recoverable_procedure"
    )
    if (
        tuple(method["procedure"]) != OPERATIONS
        or graph["candidate_sha256"] != candidate["candidate_sha256"]
        or method["max_model_tokens_per_case"] != 0
        or method["execution_authorized"] is not False
    ):
        raise ValueError("procedure contract mismatch")
    body = {
        "scope": "pv32_recoverable_procedure",
        "status": "candidate_ready",
        "capability": candidate["capability"],
        "candidate_sha256": candidate["candidate_sha256"],
        "graph_sha256": graph["graph_sha256"],
        "method_sha256": method["method_sha256"],
        "implementation_sha256": candidate["implementation_sha256"],
        "source_review_sha256": candidate["source_review_sha256"],
        "operations": list(OPERATIONS),
        "input_max_bytes_per_field": candidate["input_max_bytes_per_field"],
        "model_calls": 0,
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "production": False,
        "state_written": False,
    }
    return {**body, "procedure_sha256": digest(body)}


def serialize(procedure):
    raw = json.dumps(procedure, sort_keys=True, ensure_ascii=False, allow_nan=False)
    if len(raw.encode("utf-8")) > MAX_RECORD_BYTES:
        raise ValueError("procedure exceeds record budget")
    return raw


def recover(curriculum, transfer, source_commit, raw):
    if type(raw) is not str or len(raw.encode("utf-8")) > MAX_RECORD_BYTES:
        raise ValueError("invalid procedure record")
    record = json.loads(raw)
    expected = compile_procedure(curriculum, transfer, source_commit)
    if expected["status"] != "candidate_ready" or record != expected:
        raise ValueError("procedure identity mismatch")
    return expected


def apply(curriculum, transfer, source_commit, raw, question, answer):
    record = recover(curriculum, transfer, source_commit, raw)
    candidate = propose(curriculum, transfer, source_commit)
    observed = evaluate_case(
        curriculum, transfer, source_commit, candidate, question, answer
    )
    body = {
        "scope": "pv32_recovered_procedure_observation",
        "procedure_sha256": record["procedure_sha256"],
        "graph_sha256": record["graph_sha256"],
        "case_observation": observed,
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "production": False,
        "model_calls": 0,
    }
    return {**body, "observation_sha256": digest(body)}


if __name__ == "__main__":
    result = compile_procedure(_load(sys.argv[1]), _load(sys.argv[2]), sys.argv[3])
    print(serialize(result))
