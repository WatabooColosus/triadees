"""Read-only bridge from prepared educator sessions to experimental prompts."""

from __future__ import annotations

import hashlib
import json
from contextlib import closing
from pathlib import Path
from typing import Any

from triade.db import sqlite3
from triade.neurons.curriculum import source_domain
from triade.neurons.education_cycle import NeuronEducationCycle
from triade.neurons.functional_evidence import supported_domain
from triade.neurons.local_experiment import MAX_LESSON_CHARS
from triade.qualia.epistemic_state import project_epistemic_state
from triade.qualia.epistemic_verifier import verify_claim
from triade.qualia.evidence_provenance import compare_materials, freeze_materials
from triade.qualia.evidence_temporal import (
    review_material_lifecycle,
    review_prepared_age,
)
from triade.qualia.ontology_context import compact_context
from triade.qualia.ontology_transfer import review_lesson_graph

_ALLOWED_STATUS = {"internally_checked", "validated_in_runs", "consolidated"}


def load_prepared_lesson(
    db_path: str | Path, session_id: str, *, context_budget: int | None = None
) -> dict[str, Any]:
    """Recheck current eligibility, without altering the session or its claims."""
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as conn, conn:
        conn.execute("BEGIN")
        row = conn.execute(
            """SELECT s.neuron_id,s.state,s.lesson_json,s.independent_source_count,
            s.material_refs_json,n.name,n.domain,s.evaluation_json,s.created_at
            FROM neuron_education_sessions s JOIN neurons n ON n.id=s.neuron_id
            WHERE s.session_id=?""",
            (session_id,),
        ).fetchone()
        if row is None or row[1] != "lesson_prepared":
            raise ValueError("session not prepared")
        temporal_review = review_prepared_age(row[8])
        if temporal_review["state"] != "within_review_window":
            raise ValueError("lesson preparation requires temporal review")
        lesson = json.loads(row[2])
        domain = supported_domain(row[5], row[6])
        if domain is None:
            raise ValueError("no functional examination for neuron domain")
        ids = lesson.get("candidate_ids")
        claims = lesson.get("claims")
        if (
            lesson.get("truth_status") != "candidate"
            or not isinstance(ids, list)
            or not 1 <= len(ids) <= 5
            or any(not isinstance(i, str) or not i for i in ids)
            or len(set(ids)) != len(ids)
            or not isinstance(claims, list)
            or len(claims) != len(ids)
        ):
            raise ValueError("invalid prepared lesson")
        sources: set[str] = set()
        graph_materials: list[tuple[str, str]] = []
        context_materials: list[dict[str, str]] = []
        claim_verifications: list[dict[str, Any]] = []
        provenance_materials: list[dict[str, Any]] = []
        material_lifecycle: list[dict[str, Any]] = []
        for ident, claim in zip(ids, claims, strict=True):
            material = conn.execute(
                """SELECT content,domain,status,source_ref,source_type FROM learning_queue
                WHERE candidate_id=?""",
                (ident,),
            ).fetchone()
            if (
                material is None
                or material[1] != row[6]
                or material[2] not in _ALLOWED_STATUS
                or not material[3]
                or not isinstance(claim, str)
                or not claim.strip()
                or claim != str(material[0])[:280]
            ):
                raise ValueError("candidate changed or no longer eligible")
            provenance_materials.append(
                {
                    "candidate_id": ident,
                    "content": material[0],
                    "domain": material[1],
                    "source_ref": material[3],
                    "source_type": material[4],
                }
            )
            lifecycle = review_material_lifecycle(
                conn,
                content=str(material[0]),
                domain=str(material[1]),
                source_ref=str(material[3]),
                status=str(material[2]),
            )
            if lifecycle["state"] != "locally_eligible":
                raise ValueError("material lifecycle no longer eligible")
            material_lifecycle.append({"candidate_id": ident, **lifecycle})
            verification = verify_claim(str(material[0]))
            if verification.get("claim_refuted"):
                raise ValueError("lesson contains a refuted arithmetic claim")
            claim_verifications.append({"candidate_id": ident, **verification})
            graph_materials.append((str(material[0]), str(material[3])))
            context_materials.append(
                {"candidate_id": ident, "claim": claim, "source_ref": str(material[3])}
            )
            sources.update(
                NeuronEducationCycle._material_source_refs(
                    {"content": material[0], "source_ref": material[3]}
                )
            )
        required = json.loads(row[7]).get("required_independent_sources", 2)
        origins = {source_domain(ref) for ref in sources} - {""}
        if (
            type(required) is not int
            or not 2 <= required <= 5
            or row[3] < required
            or len(origins) < required
            or sources != set(json.loads(row[4]))
            or sources != set(lesson.get("provenance", []))
        ):
            raise ValueError("lesson source contract no longer satisfied")
        provenance = compare_materials(
            lesson.get("material_manifest"), freeze_materials(provenance_materials)
        )
        if provenance["status"] == "changed":
            raise ValueError("prepared material provenance changed")
        ontology = review_lesson_graph(conn, domain=row[6], materials=graph_materials)
        if ontology["status"] in {"contested", "review_budget_exceeded"}:
            raise ValueError("ontology review requires independent resolution")
        material_text = "\n".join(f"- {claim}" for claim in claims)
        projection = None
        if context_budget is not None:
            projection = compact_context(
                context_materials,
                objective=str(lesson.get("objective") or ""),
                max_chars=context_budget,
            )
            original_sha256 = hashlib.sha256(material_text.encode()).hexdigest()
            material_text = projection.pop("context")
            projection["original_lesson_sha256"] = original_sha256
            for selected in projection["selected"]:
                selected["claim_sha256"] = hashlib.sha256(
                    selected.pop("claim").encode()
                ).hexdigest()
        if len(material_text) > MAX_LESSON_CHARS:
            raise ValueError("lesson exceeds laboratory budget")
        return {
            "session_id": session_id,
            "neuron_id": row[0],
            "domain": domain,
            "candidate_ids": ids,
            "lesson": material_text,
            "lesson_sha256": hashlib.sha256(material_text.encode()).hexdigest(),
            "source_refs": sorted(sources),
            "truth_status": "candidate",
            "ontology_review": ontology,
            "epistemic_state": project_epistemic_state(ontology),
            "claim_verifications": claim_verifications,
            "material_provenance": provenance,
            "temporal_review": temporal_review,
            "material_lifecycle": material_lifecycle,
            "context_projection": projection,
            "promotion_allowed": False,
        }
