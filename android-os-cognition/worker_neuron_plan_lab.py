"""One explicit, evidence-bound synthetic neuronal proposal; never an education worker."""

import json
import re
from hashlib import sha256
from pathlib import Path

from mobile_governor import admission

from triade.constitution.autonomy import authorize_task
from triade.core.mobile_neuron_planning import plan_mobile_neuron
from triade.core.runner_isolated_recovery import recover_isolated_cycle
from triade.db import sqlite3
from triade.runtime.task_leases import AutonomousTaskStore

TASK = "central_learning_observation"


class WorkerNeuronPlanLab:
    def __init__(self, *, db_path, runs_dir, host, read_resources, worker_id):
        self.db = Path(db_path)
        self.runs = Path(runs_dir).resolve()
        self.store = AutonomousTaskStore(self.db)
        self.host = host
        self.read_resources = read_resources
        self.worker_id = worker_id

    def _allowed(self):
        try:
            reading = self.read_resources()
            age = reading.get("ageMillis")
            return (
                authorize_task(TASK).allowed
                and self.host.allowed() is True
                and self.host.foregroundPending() is False
                and type(age) is int
                and 0 <= age <= 5000
                and admission(reading)["status"] == "PASS"
            )
        except Exception:  # noqa: BLE001 - foreign host boundary fails closed
            return False

    def _evidence(self, run_id):
        if not isinstance(run_id, str) or not re.fullmatch(
            r"run-[0-9]{8}-[0-9]{6}-[0-9a-f]{8}", run_id
        ):
            raise ValueError("invalid synthetic run identifier")
        path = self.runs / run_id
        if path.is_symlink():
            raise ValueError("symlinked synthetic run")
        evidence = recover_isolated_cycle(self.db, path)
        if evidence["diagnostic"] != "response_echo":
            raise ValueError("no recovered echo diagnosis")
        return {
            "scope": "synthetic_neuron_plan",
            "run_id": run_id,
            "evidence_ref": evidence["output_reference"],
        }

    def submit(self, run_id):
        if not self._allowed():
            raise RuntimeError("proposal admission denied")
        payload = self._evidence(run_id)
        task = self.store.enqueue(
            TASK, payload, idempotency_key="synthetic-neuron-plan:" + run_id
        )
        if task["task_type"] != TASK or task["payload"] != payload:
            raise ValueError("proposal task conflict")
        return task

    def step(self, task_id):
        base = {
            "scope": "synthetic_neuron_plan",
            "learning_admitted": False,
            "promotion_allowed": False,
            "native_execution_authorized": False,
        }
        if not self._allowed():
            return {**base, "status": "deferred"}
        task = self.store.get(task_id)
        if task is None or task["task_type"] != TASK:
            return {**base, "status": "blocked"}
        payload = task["payload"]
        if payload.get("scope") != base["scope"]:
            return {**base, "status": "blocked"}
        if self._evidence(payload.get("run_id")) != payload:
            return {**base, "status": "blocked"}
        if task["status"] == "observed":
            return {**base, "status": "already_observed"}
        claimed = self.store.claim_task(task_id, self.worker_id, lease_seconds=10)
        if claimed is None:
            return {**base, "status": "not_claimable"}
        identity = (task_id, self.worker_id, claimed["lease_generation"])
        if not self._allowed():
            self.store.defer_unstarted(*identity, "proposal_admission_changed")
            return {**base, "status": "deferred"}
        if not self.store.start_live(*identity):
            return {**base, "status": "lease_lost"}
        plan = plan_mobile_neuron(
            self.db, evidence_refs=[payload["evidence_ref"]], reason="response_echo"
        )
        if (
            not self._allowed()
            or self._evidence(payload["run_id"]) != payload
            or plan["status"] != "candidate_plan"
            or any(
                plan.get(flag) is not False
                for flag in (
                    "execution_authorized",
                    "learning_admitted",
                    "promotion_allowed",
                )
            )
        ):
            return {**base, "status": "discarded"}
        receipt = {**base, "source": payload, "proposal": plan}
        recorded = self.store.mark_observed_live(
            *identity, "synthetic_neuron_proposal", observation_record=receipt
        )
        return {**base, "status": "observed" if recorded else "lease_lost"}

    def read(self, task_id):
        with sqlite3.connect(self.db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
            row = conn.execute(
                "SELECT r.record_json,r.record_sha256 FROM autonomous_observation_receipts r "
                "JOIN autonomous_tasks t ON t.task_id=r.task_id "
                "WHERE r.task_id=? AND t.status='observed' "
                "AND t.lease_generation=r.lease_generation",
                (task_id,),
            ).fetchone()
        if row is None or sha256(row[0].encode("utf-8")).hexdigest() != row[1]:
            raise ValueError("proposal receipt unavailable or inconsistent")
        return json.loads(row[0])
