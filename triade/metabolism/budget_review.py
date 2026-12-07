"""Read-only review of recorded metabolic costs; not an admission gate."""

from __future__ import annotations

from contextlib import closing
from datetime import UTC, datetime, timedelta
from math import isfinite
from pathlib import Path
from typing import Any

from triade.db import sqlite3

from .budget import BudgetTracker
from .contracts import ResourceBudget

MAX_RECEIPTS = 4096


def _valid(value: Any) -> bool:
    return type(value) in (int, float) and isfinite(value) and value >= 0


def review_budget(
    db_path: Path,
    *,
    cycle_id: int,
    estimated: ResourceBudget,
    as_of: datetime,
) -> dict[str, Any]:
    """Project CPU/wall-time costs from a consistent, bounded ledger snapshot.

    Historical zero measurements may be defaults, not observations.
    RSS is a sampled process value, never a summed or measured peak.
    No reservations, freshness proof, or execution authority are supplied.
    """
    if type(cycle_id) is not int or cycle_id <= 0:
        raise ValueError("invalid cycle")
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("timezone required")
    as_of = as_of.astimezone(UTC)
    if any(not _valid(value) for value in estimated.to_dict().values()):
        raise ValueError("invalid estimated budget")
    cycle_limits = BudgetTracker.PER_CYCLE_LIMITS
    hour_limit = BudgetTracker.HOURLY_LIMITS["cpu_seconds"]
    day_limit = BudgetTracker.DAILY_LIMITS["cpu_seconds"]
    day_start = as_of - timedelta(days=1)
    hour_start = as_of - timedelta(hours=1)
    uri = db_path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        if (
            conn.execute(
                "SELECT 1 FROM metabolic_cycle WHERE cycle_id=?", (cycle_id,)
            ).fetchone()
            is None
        ):
            raise ValueError("unknown metabolic cycle")
        rows = conn.execute(
            """SELECT r.cycle_id,r.need_id,r.finished_at,r.cpu_seconds,
            r.ram_mb,r.duration_ms,n.need_id AS linked_need
            FROM metabolic_receipts r
            LEFT JOIN metabolic_needs n ON n.need_id=r.need_id
                AND n.cycle_id=r.cycle_id
            WHERE r.stage='execute' AND r.status!='dry_run'
            AND (r.cycle_id=? OR julianday(r.finished_at)>=julianday(?)
                OR julianday(r.finished_at) IS NULL)
            LIMIT ?""",
            (cycle_id, day_start.isoformat(), MAX_RECEIPTS + 1),
        ).fetchall()
        unresolved = conn.execute(
            """SELECT 1 FROM metabolic_needs n
            WHERE n.status IN ('running','completed','error','failure')
            AND (
                n.cycle_id=? OR n.status='running'
                OR julianday(COALESCE(n.finished_at,n.started_at,n.created_at))
                    >= julianday(?)
                OR julianday(COALESCE(n.finished_at,n.started_at,n.created_at))
                    IS NULL
            )
            AND NOT EXISTS (
                SELECT 1 FROM metabolic_receipts r
                WHERE r.need_id=n.need_id AND r.cycle_id=n.cycle_id
                AND r.stage='execute' AND r.status!='dry_run'
            ) LIMIT 1""",
            (cycle_id, day_start.isoformat()),
        ).fetchone()
    if len(rows) > MAX_RECEIPTS:
        raise ValueError("receipt budget exceeded")
    cycle_cpu = hour_cpu = day_cpu = cycle_seconds = 0.0
    rss_samples = []
    seen: set[tuple[int, str]] = set()
    cycle_count = 0
    reasons = []
    if unresolved is not None:
        reasons.append("unresolved_or_missing_execution_receipt")
    for row in rows:
        key = (row["cycle_id"], row["need_id"])
        if key in seen:
            reasons.append("duplicate_execution_receipt")
        seen.add(key)
        if row["linked_need"] is None:
            reasons.append("orphan_execution_receipt")
        try:
            stamp = datetime.fromisoformat(row["finished_at"])
            if stamp.tzinfo is None or stamp > as_of:
                raise ValueError("invalid receipt timestamp")
        except (TypeError, ValueError):
            reasons.append("invalid_receipt_timestamp")
            continue
        cpu, ram, duration = row["cpu_seconds"], row["ram_mb"], row["duration_ms"]
        if not all(_valid(value) for value in (cpu, ram, duration)):
            reasons.append("invalid_recorded_measurement")
            continue
        if cpu == 0 or ram == 0 or duration == 0:
            reasons.append("ambiguous_zero_measurement")
        if stamp >= day_start:
            day_cpu += cpu
        if stamp >= hour_start:
            hour_cpu += cpu
        if row["cycle_id"] == cycle_id:
            cycle_count += 1
            cycle_cpu += cpu
            cycle_seconds += duration / 1000
            if ram > 0:
                rss_samples.append(ram)
    projected = {
        "cycle_cpu_seconds": cycle_cpu + estimated.cpu_seconds_max,
        "hour_cpu_seconds": hour_cpu + estimated.cpu_seconds_max,
        "day_cpu_seconds": day_cpu + estimated.cpu_seconds_max,
        "cycle_task_seconds": cycle_seconds + estimated.duration_seconds_max,
        "cycle_execution_receipts": cycle_count + 1,
        "requested_ram_mb": estimated.ram_mb_max,
    }
    for metric, limit in (
        ("cycle_cpu_seconds", cycle_limits["cpu_seconds"]),
        ("hour_cpu_seconds", hour_limit),
        ("day_cpu_seconds", day_limit),
        ("cycle_task_seconds", cycle_limits["duration_seconds"]),
        ("cycle_execution_receipts", cycle_limits["needs_count"]),
        ("requested_ram_mb", cycle_limits["ram_mb"]),
    ):
        if projected[metric] > limit:
            reasons.append(f"projected_limit_exceeded:{metric}")
    return {
        "status": "review_required" if reasons else "within_recorded_limits",
        "cycle_id": cycle_id,
        "recorded_cpu_seconds": cycle_cpu,
        "recorded_hour_cpu_seconds": hour_cpu,
        "recorded_day_cpu_seconds": day_cpu,
        "max_sampled_process_rss_mb": max(rss_samples, default=None),
        "peak_ram_mb": None,
        "energy_joules": None,
        "projected": projected,
        "reasons": sorted(set(reasons)),
        "measurement_provenance_verified": False,
        "reservations_checked": False,
        "execution_authorized": False,
        "promotion_allowed": False,
    }
