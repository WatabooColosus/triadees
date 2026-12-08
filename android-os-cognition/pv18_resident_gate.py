"""Stateful preview for bounded resident maintenance; no model or task execution."""

from __future__ import annotations

import json

from mobile_governor import admission
from pv17_rest_policy import SECOND, RestState, advise

from triade.metabolism.contracts import MetabolicNeed, MetabolicPolicy
from triade.metabolism.policy import PolicyEngine


class ResidentGate:
    """Combine the existing mobile governor with recovery hysteresis."""

    def __init__(self, supervisor_cadence: bool = False) -> None:
        self._state = RestState()
        self._max_gap_ns = (35 if supervisor_cadence else 5) * SECOND
        self._policy = PolicyEngine(
            MetabolicPolicy(enabled_kinds=frozenset({"health_check"}))
        )

    def review_json(self, raw: str, native_now_ns: int) -> str:
        return json.dumps(
            self.review(json.loads(str(raw)), native_now_ns=native_now_ns)
        )

    def review(self, reading: dict, *, native_now_ns: int) -> dict:
        self._state, rest = advise(
            reading,
            now_ns=native_now_ns,
            previous=self._state,
            need=MetabolicNeed("pv18-maintenance", "health_check"),
            policy=self._policy,
            mode="light",
            max_gap_ns=self._max_gap_ns,
        )
        canonical = {"status": "BLOCKED", "reason": "recovery_not_ready"}
        if rest["recommendation"] == "eligible_for_native_review":
            canonical = admission(reading)
        eligible = canonical["status"] == "PASS"
        if not eligible and rest["recommendation"] == "eligible_for_native_review":
            self._state = RestState(last_sample_ns=self._state.last_sample_ns)
        return {
            "status": "PREVIEW_ELIGIBLE" if eligible else "DEFERRED",
            "rest": rest,
            "canonical": canonical,
            "scope": "bounded_resident_maintenance_preview",
            "execution_authorized": False,
            "native_clock_binding_verified": False,
            "model_generation_allowed": False,
            "full_worker_loop": False,
            "production_activated": False,
        }
