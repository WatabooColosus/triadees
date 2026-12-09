"""PV32.4: reuse an existing bounded symbolic capability in the host lab."""

import inspect
import json
import sys
from hashlib import sha256

from mobile_cycle import is_response_echo
from pv31_independent_review import digest
from pv31_integral_review import _load
from pv32_adaptive_formation import prepare

MAX_INPUT_BYTES = 4096
CAPABILITY = "output_governance:response_echo:normalized_words_v1"


def _implementation_digest():
    return sha256(inspect.getsource(is_response_echo).encode("utf-8")).hexdigest()


def propose(curriculum, transfer, source_commit):
    formation = prepare(curriculum, transfer, source_commit)
    base = {
        "scope": "pv32_specialized_capability_candidate",
        "capability": CAPABILITY,
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "production": False,
        "model_calls": 0,
        "registry_written": False,
    }
    if formation["status"] != "candidate_methods_ready":
        return {**base, "status": "deferred"}
    method = next(
        row for row in formation["methods"] if row["method"] == "specialized_detector"
    )
    result = {
        **base,
        "status": "candidate_ready",
        "creator": "reuse_existing_implementation",
        "implementation": "mobile_cycle.is_response_echo",
        "implementation_sha256": _implementation_digest(),
        "formation_sha256": formation["formation_sha256"],
        "method_sha256": method["method_sha256"],
        "source_review_sha256": formation["source_review_sha256"],
        "input_max_bytes_per_field": MAX_INPUT_BYTES,
        "input_schema": ["question", "answer"],
        "output_schema": "boolean_literal_normalized_equality",
        "acceptance": method["acceptance"],
        "next_stage": "ontology_review",
    }
    return {**result, "candidate_sha256": digest(result)}


def evaluate_case(curriculum, transfer, source_commit, candidate, question, answer):
    """Run only the fixed function; no arbitrary code, tools, or production route."""
    expected = propose(curriculum, transfer, source_commit)
    if expected["status"] != "candidate_ready" or candidate != expected:
        raise ValueError("candidate identity mismatch")
    if not all(
        type(value) is str
        and 1 <= len(value.encode("utf-8")) <= MAX_INPUT_BYTES
        and value.strip()
        for value in (question, answer)
    ):
        raise ValueError("invalid specialized capability input")
    observed = is_response_echo(question, answer)
    if type(observed) is not bool:
        raise ValueError("invalid specialized capability output")
    result = {
        "scope": "pv32_symbolic_case_observation",
        "candidate_sha256": candidate["candidate_sha256"],
        "input_sha256": digest([question, answer]),
        "observed": observed,
        "model_calls": 0,
        "execution_authorized": False,
        "production": False,
        "learning_admitted": False,
        "promotion_allowed": False,
    }
    return {**result, "observation_sha256": digest(result)}


if __name__ == "__main__":
    result = propose(_load(sys.argv[1]), _load(sys.argv[2]), sys.argv[3])
    print(json.dumps(result, sort_keys=True, allow_nan=False))
