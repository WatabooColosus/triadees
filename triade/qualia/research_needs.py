"""Bounded research priorities derived from actual educational review needs."""

from __future__ import annotations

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
    for session_id, neuron_id, domain, created_at in rows:
        if review_prepared_age(created_at)["state"] == "review_due":
            return {
                "session_id": session_id,
                "related_neuron_id": int(neuron_id),
                "domain": str(domain),
                "reason": "prepared_lesson_review_due",
                "research_authorized": False,
                "promotion_allowed": False,
            }
    return None
