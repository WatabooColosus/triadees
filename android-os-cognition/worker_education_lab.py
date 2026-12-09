"""Explicit queued education probe, one generation per phase, no promotion."""

import json
from hashlib import sha256

from echo_evaluation import HELD_OUT
from echo_metabolic_lab import EchoMetabolicLab

from triade.db import sqlite3
from triade.neurons.curriculum import operational_curriculum

PHASES = ("baseline", "assisted", "unassisted_repeat")
TASK = "neuron_education_cycle"


class WorkerEducationLab:
    def __init__(self, proposal_lab, provider):
        self.plan = proposal_lab
        self.store = proposal_lab.store
        self.probe = EchoMetabolicLab(
            provider,
            permitted=proposal_lab.host.allowed,
            foreground_pending=proposal_lab.host.foregroundPending,
            read_resources=proposal_lab.read_resources,
        )

    def _receipt(self, task_id):
        with sqlite3.connect(
            self.plan.db.resolve().as_uri() + "?mode=ro", uri=True
        ) as conn:
            row = conn.execute(
                "SELECT r.record_json,r.record_sha256 FROM autonomous_observation_receipts r "
                "JOIN autonomous_tasks t ON t.task_id=r.task_id "
                "WHERE t.task_id=? AND t.task_type=? AND t.status='observed' "
                "AND t.lease_generation=r.lease_generation",
                (task_id, TASK),
            ).fetchone()
        if row is None or sha256(row[0].encode("utf-8")).hexdigest() != row[1]:
            raise ValueError("education receipt unavailable")
        return json.loads(row[0])

    def _payload(self, proposal_id, case_id, phase, parent_id):
        if phase not in PHASES or case_id not in {row[0] for row in HELD_OUT}:
            raise ValueError("unsupported education case")
        proposal = self.plan.read(proposal_id)
        curriculum = operational_curriculum("response_echo")
        if (
            proposal.get("scope") != "synthetic_neuron_plan"
            or proposal["proposal"]["status"] != "candidate_plan"
            or proposal["proposal"]["curriculum"] != curriculum
            or self.plan._evidence(proposal["source"]["run_id"]) != proposal["source"]
            or proposal["learning_admitted"] is not False
            or proposal["promotion_allowed"] is not False
        ):
            raise ValueError("invalid education proposal")
        if phase == "baseline":
            if parent_id:
                raise ValueError("baseline has no parent")
        else:
            parent = self._receipt(parent_id)
            source = parent["source"]
            if (
                source["proposal_id"] != proposal_id
                or source["case_id"] != case_id
                or source["phase"] != PHASES[PHASES.index(phase) - 1]
                or parent["report"]["status"] not in {"scored", "unscorable"}
            ):
                raise ValueError("previous recorded phase required")
        return {
            "scope": "synthetic_worker_education",
            "proposal_id": proposal_id,
            "case_id": case_id,
            "phase": phase,
            "parent_id": parent_id,
            "curriculum_sha256": curriculum["sha256"],
        }

    def submit(self, proposal_id, case_id, phase, *, parent_id=""):
        if self.probe._check() is not None:
            raise RuntimeError("education admission denied")
        payload = self._payload(proposal_id, case_id, phase, parent_id)
        task = self.store.enqueue(
            TASK,
            payload,
            idempotency_key=f"education:{proposal_id}:{case_id}:{phase}",
            max_attempts=2,
        )
        if task["task_type"] != TASK or task["payload"] != payload:
            raise ValueError("education task conflict")
        return task

    def step(self, task_id):
        base = {
            "scope": "synthetic_worker_education",
            "native_execution_attested": False,
            "learning_demonstrated": False,
            "promotion_allowed": False,
        }
        if self.probe._check() is not None:
            return {**base, "status": "deferred"}
        task = self.store.get(task_id)
        if task is None or task["task_type"] != TASK:
            return {**base, "status": "blocked"}
        p = task["payload"]
        if p != self._payload(
            p["proposal_id"], p["case_id"], p["phase"], p["parent_id"]
        ):
            return {**base, "status": "blocked"}
        if task["status"] == "observed":
            return {**base, "status": "already_observed"}
        worker = self.plan.worker_id
        claim = self.store.claim_task(task_id, worker, lease_seconds=30)
        if claim is None:
            return {**base, "status": "not_claimable"}
        identity = (task_id, worker, claim["lease_generation"])
        if self.probe._check() is not None:
            self.store.defer_unstarted(*identity, "education_admission_changed")
            return {**base, "status": "deferred"}
        if not self.store.start_live(*identity):
            return {**base, "status": "lease_lost"}
        outcome = self.probe.step(p["case_id"], phase=p["phase"])
        if outcome["status"] not in {"MEASURED", "FAILED"}:
            return {**base, "status": "discarded"}
        if self.probe._check() is not None:
            return {**base, "status": "discarded"}
        if p != self._payload(
            p["proposal_id"], p["case_id"], p["phase"], p["parent_id"]
        ):
            return {**base, "status": "discarded"}
        receipt = {**base, "source": p, "report": outcome["report"]}
        changed = self.store.mark_observed_live(
            *identity, "synthetic_education_measurement", observation_record=receipt
        )
        return {**base, "status": "observed" if changed else "lease_lost"}

    def review(self, final_task_id):
        final = self._receipt(final_task_id)
        assisted = self._receipt(final["source"]["parent_id"])
        baseline = self._receipt(assisted["source"]["parent_id"])
        records = [baseline, assisted, final]
        if [row["source"]["phase"] for row in records] != list(PHASES):
            raise ValueError("incomplete education sequence")
        for row in records:
            p = row["source"]
            if p != self._payload(
                p["proposal_id"], p["case_id"], p["phase"], p["parent_id"]
            ):
                raise ValueError("education sequence mismatch")
        reports = [row["report"] for row in records]
        case = next(row for row in HELD_OUT if row[0] == final["source"]["case_id"])
        for record, report in zip(records, reports, strict=True):
            source = record["source"]
            observed = report.get("observed")
            expected_curriculum = (
                source["curriculum_sha256"] if source["phase"] == "assisted" else None
            )
            if (
                report.get("case_id") != case[0]
                or report.get("phase") != source["phase"]
                or report.get("expected") is not case[3]
                or (observed is not None and type(observed) is not bool)
                or report.get("passed") is not (observed is case[3])
                or report.get("status")
                != ("unscorable" if observed is None else "scored")
                or report.get("curriculum_sha256") != expected_curriculum
                or (observed is not None and report.get("generation_ok") is not True)
                or any(
                    report.get(flag) is not False
                    for flag in (
                        "native_execution_attested",
                        "weights_updated",
                        "learning_demonstrated",
                        "promotion_allowed",
                    )
                )
            ):
                raise ValueError("invalid education measurement")
        return {
            "scope": "single_case_synthetic_education_review",
            "reports": reports,
            "assistance_improved": not reports[0]["passed"] and reports[1]["passed"],
            "unassisted_passed": reports[2]["passed"],
            "independent_verification_completed": False,
            "native_execution_attested": False,
            "learning_demonstrated": False,
            "promotion_allowed": False,
        }
