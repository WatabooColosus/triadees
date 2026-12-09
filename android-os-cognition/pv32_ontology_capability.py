"""PV32.5: candidate capability concepts and provenance-bound ontology queries."""

import json
import sys

from pv16_ontology_candidate import Fact, Rule, resolve
from pv31_independent_review import digest
from pv31_integral_review import _load
from pv32_specialized_creator import propose

from triade.core.architecture_contract import architecture_snapshot

RELATIONS = (
    ("purpose", "literal_normalized_equality", "compare_complete_word_sequences"),
    ("execution_kind", "symbolic", "no_model_required"),
    ("admission", "candidate", "independent_review_required"),
    ("input_scope", "bounded_text_pair", "question_and_answer"),
)
RULES = {
    relation: Rule(
        domain="output_governance",
        relation=relation,
        alternatives=((value, meaning),),
    )
    for relation, value, meaning in RELATIONS
}


def build(curriculum, transfer, source_commit):
    candidate = propose(curriculum, transfer, source_commit)
    base = {
        "scope": "pv32_ontology_capability_candidate",
        "owner": "hypothalamus",
        "subsystem": "qualia",
        "execution_authorized": False,
        "learning_admitted": False,
        "promotion_allowed": False,
        "production": False,
        "model_calls": 0,
        "state_written": False,
    }
    if candidate["status"] != "candidate_ready":
        return {**base, "status": "deferred"}
    architecture = architecture_snapshot()
    if (
        "qualia" not in architecture["internal"]["hypothalamus"]
        or "ontology" not in architecture["internal"]["qualia"]
    ):
        raise ValueError("ontology ownership mismatch")
    source = "sha256:" + candidate["candidate_sha256"]
    facts = [
        {
            "subject": candidate["capability"],
            "relation": relation,
            "value": value,
            "source": source,
            "negated": False,
        }
        for relation, value, _ in RELATIONS
    ]
    result = {
        **base,
        "status": "candidate_graph_ready",
        "candidate_sha256": candidate["candidate_sha256"],
        "implementation_sha256": candidate["implementation_sha256"],
        "architecture_sha256": digest(architecture),
        "subject": candidate["capability"],
        "facts": facts,
        "limits": {
            "max_input_bytes_per_field": candidate["input_max_bytes_per_field"],
            "semantic_equivalence_supported": False,
            "arbitrary_execution_supported": False,
        },
        "next_stage": "recoverable_procedure_review",
    }
    return {**result, "graph_sha256": digest(result)}


def query(curriculum, transfer, source_commit, graph, relation):
    expected = build(curriculum, transfer, source_commit)
    if expected["status"] != "candidate_graph_ready" or graph != expected:
        raise ValueError("ontology graph identity mismatch")
    if relation not in RULES:
        return {
            "status": "unknown",
            "answer": None,
            "execution_authorized": False,
            "learning_admitted": False,
            "production": False,
        }
    result = resolve(
        RULES[relation],
        subject=graph["subject"],
        facts=tuple(Fact(**fact) for fact in graph["facts"]),
    )
    return {
        **result,
        "graph_sha256": graph["graph_sha256"],
        "candidate_only": True,
        "execution_authorized": False,
        "learning_admitted": False,
        "production": False,
    }


if __name__ == "__main__":
    result = build(_load(sys.argv[1]), _load(sys.argv[2]), sys.argv[3])
    print(json.dumps(result, sort_keys=True, allow_nan=False))
