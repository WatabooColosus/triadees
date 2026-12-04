"""Asesoramiento neuronal local, previo a la planeacion."""

import re
import sqlite3
import unicodedata

from pathlib import Path
from contextlib import closing

from .experimental_neuron_runtime import should_activate

DOMAINS = {
    "cognitive_coordination",
    "neuron_design",
    "neuron_formation",
}

def resolve_domain(text, explicit=None):

    if explicit:
        domain = str(explicit).strip().lower()
        return domain if domain in DOMAINS else None

    text = "".join(
        c for c in unicodedata.normalize(
            "NFKD", str(text).lower()
        )
        if not unicodedata.combining(c)
    ).strip()

    patterns = {
        "neuron_design": (
            r"^(?:por favor[,: ]+)?"
            r"(?:crea|crear|disena|disenar|define|definir)"
            r"\s+(?:una\s+)?(?:nueva\s+)?neurona\b"
        ),
        "neuron_formation": (
            r"^(?:por favor[,: ]+)?"
            r"(?:evalua|evaluar|entrena|entrenar|forma|formar)"
            r"\s+(?:una\s+|la\s+)?neurona\b"
        ),
        "cognitive_coordination": (
            r"^(?:por favor[,: ]+)?"
            r"(?:audita|auditar|coordina|coordinar|revisa)"
            r"\s+(?:las\s+)?misiones\b"
        ),
    }

    for domain, pattern in patterns.items():
        if re.search(pattern, text):
            return domain

    return None


def build_advice(db_path, text, signals, explicit=None):

    domain = resolve_domain(text, explicit)

    if domain is None:
        return None

    if getattr(signals, "risk", None) != "low":
        return None

    uri = Path(db_path).resolve().as_uri()+"?mode=ro"

    with closing(sqlite3.connect(
        uri, uri=True, timeout=1
    )) as db:

        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")

        rows = db.execute(
            """SELECT id, name, domain, status,
                      triggers, contract_json
               FROM neurons
               WHERE domain=? AND status='stable'
               ORDER BY id LIMIT 2""",
            (domain,)
        ).fetchall()

        # Evitar atribuir una función ambigua.
        if len(rows) != 1:
            return None

        neuron = dict(rows[0])

        match = should_activate(
            neuron,
            user_input=text,
            context={"semantic_domain": domain},
            signals=signals,
            edge_usage={}
        )

        if not match["active"]:
            return None

        missions = db.execute(
            """SELECT COUNT(*) FROM neuron_missions
               WHERE status IN ('stable','experimental')"""
        ).fetchone()[0]

        covered = db.execute(
            """SELECT COUNT(DISTINCT m.id)
               FROM neuron_missions m
               JOIN neuron_work_cycles c
                 ON c.mission_id=m.id
               WHERE m.status IN ('stable','experimental')
                 AND c.status='completed'"""
        ).fetchone()[0]

        registered = db.execute(
            "SELECT COUNT(*) FROM neurons"
        ).fetchone()[0]

        trained = db.execute(
            """SELECT COUNT(DISTINCT n.id)
               FROM neurons n
               JOIN neuron_training t
                 ON t.neuron_id=n.id"""
        ).fetchone()[0]

    if domain == "cognitive_coordination":
        observation = (
            f"Observar cobertura de misiones: "
            f"{covered} de {missions} con ciclos completados."
        )

    elif domain == "neuron_design":
        observation = (
            f"Revisar {registered} registros neuronales "
            "antes de proponer capacidades duplicadas."
        )

    else:
        observation = (
            f"Evaluar cobertura formativa: "
            f"{trained} de {registered} registros "
            "con historial de entrenamiento."
        )

    return {
        "domain": domain,
        "neuron_id": neuron["id"],
        "observation": observation,
        "missions": missions,
        "missions_with_cycles": covered,
        "registered": registered,
        "with_training_records": trained,
        "scope": "read_only_advisory",
        "learning_verified": False,
        "authorization_granted": False,
    }


def advice_for_response(advice, signals, safety, constitution):
    """Admite exclusivamente datos operativos de lectura."""

    if not isinstance(advice, dict):
        return None

    if getattr(signals, "risk", None) != "low":
        return None

    if getattr(safety, "status", None) != "approved":
        return None

    if getattr(safety, "human_approval_required", True):
        return None

    if not isinstance(constitution, dict):
        return None

    if (
        constitution.get("status") != "allow"
        or constitution.get("violations") != 0
    ):
        return None

    if advice.get("scope") != "read_only_advisory":
        return None

    if advice.get("authorization_granted") is not False:
        return None

    if advice.get("learning_verified") is not False:
        return None

    domain = advice.get("domain")

    if domain not in DOMAINS:
        return None

    keys = (
        "neuron_id",
        "missions",
        "missions_with_cycles",
        "registered",
        "with_training_records",
    )

    for key in keys:
        value = advice.get(key)

        if type(value) is not int or value < 0:
            return None

    if advice["neuron_id"] == 0:
        return None

    if advice["missions_with_cycles"] > advice["missions"]:
        return None

    if advice["with_training_records"] > advice["registered"]:
        return None

    # No transmitir instrucciones ni texto arbitrario.
    return {
        "domain": domain,
        **{key: advice[key] for key in keys},
        "scope": "local_operational_data",
        "authorization_granted": False,
        "learning_verified": False,
    }
