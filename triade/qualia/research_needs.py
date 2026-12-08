"""Bounded research priorities derived from actual educational review needs."""

from __future__ import annotations

import os
from typing import Any

from triade.db import sqlite3
from triade.qualia.evidence_temporal import review_prepared_age


def next_refresh_need(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """Select a latest expired lesson, respecting the existing research history.

    A need is not research authorization, source validation, or a new fact.
    The bounded scan is deliberately incomplete.
    """
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if not {
        "neurons",
        "neuron_education_sessions",
        "governed_research_runs",
    }.issubset(tables):
        return None
    rows = conn.execute(
        """SELECT s.session_id,s.neuron_id,n.domain,s.created_at
        FROM neuron_education_sessions s JOIN neurons n ON n.id=s.neuron_id
        WHERE s.state='lesson_prepared' AND n.status='experimental'
          AND n.domain IS NOT NULL AND n.domain!=''
          AND NOT EXISTS (
              SELECT 1 FROM neuron_education_sessions newer
              WHERE newer.neuron_id=s.neuron_id AND
              (datetime(newer.created_at)>datetime(s.created_at) OR
               (datetime(newer.created_at)=datetime(s.created_at)
                AND newer.rowid>s.rowid))
          )
          AND NOT EXISTS (
              SELECT 1 FROM governed_research_runs r
              WHERE r.scope=n.domain
                AND datetime(r.created_at)>datetime('now','-1 day')
          )
        ORDER BY datetime(s.created_at),s.session_id LIMIT 32"""
    ).fetchall()
    candidates = []
    ranked = os.getenv("TRIADE_COGNITIVE_UTILITY") == "1"
    for session_id, neuron_id, domain, created_at in rows:
        age = review_prepared_age(created_at)
        if age["state"] != "review_due":
            continue
        need = {
            "session_id": session_id,
            "related_neuron_id": int(neuron_id),
            "domain": str(domain),
            "reason": "prepared_lesson_review_due",
            "research_authorized": False,
            "promotion_allowed": False,
        }
        if not ranked:
            return need
        demand = None
        failures = None
        if {"neuron_activity", "runs"}.issubset(tables):
            demand = len(
                conn.execute(
                    """SELECT DISTINCT a.run_id FROM neuron_activity a
                    JOIN runs r ON r.run_id=a.run_id
                    WHERE a.neuron_id=? AND a.activated=1 AND r.status='ok'
                      AND r.source='console'
                      AND datetime(a.created_at)>=datetime('now','-30 days')
                    LIMIT 8""",
                    (neuron_id,),
                ).fetchall()
            )
        if "neuron_functional_assessments" in tables:
            scores = conn.execute(
                """SELECT score FROM neuron_functional_assessments
                WHERE neuron_id=?
                  AND datetime(created_at)>=datetime('now','-30 days')
                ORDER BY created_at DESC,id DESC LIMIT 8""",
                (neuron_id,),
            ).fetchall()
            failures = sum(row[0] == 0 for row in scores) if scores else None
        need["utility"] = {
            "policy": "observed_demand_gap_v1",
            "recent_console_runs_capped": demand,
            "recent_functional_failures_capped": failures,
            "age_seconds": age["age_seconds"],
            "compute_cost_verified": False,
            "benefit_verified": False,
        }
        candidates.append(need)
    if not candidates:
        return None
    # Demand and failed probes are planning proxies, not measured benefit.
    # With no comparable measurements, fall back to the oldest preparation.
    return max(
        candidates,
        key=lambda item: (
            item["utility"]["recent_console_runs_capped"] or 0,
            item["utility"]["recent_functional_failures_capped"] or 0,
            item["utility"]["age_seconds"],
        ),
    )
