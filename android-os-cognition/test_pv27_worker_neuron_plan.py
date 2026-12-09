"""Route a real synthetic Runner rejection into a bounded neuronal proposal."""

import json
import tempfile
import unittest
from pathlib import Path

from pv30_bodega_lab import find_need, read_memory, store_experience
from pv30_creator_lab import create_candidate
from pv30_creator_lab import read_candidate as read_creator_candidate
from pv30_crystal_lab import fuse_experiences
from pv30_cycle_lab import advance_cycle
from pv30_educator_lab import advance_education
from pv30_mission_lab import direct_next
from pv30_qualia_lab import interpret_education
from pv30_trainer_lab import prepare_formation, read_formation
from pv31_resident_cycle import ResidentCycleTurn
from triade.models.android_native_provider import (
    MODEL,
    MODEL_SHA,
    AndroidNativeProvider,
)
from worker_education_cohort import review_cohort
from worker_education_consolidation import consolidate_cohort, read_candidate
from worker_education_experience import archive_education_review
from worker_education_lab import WorkerEducationLab
from worker_neuron_plan_lab import WorkerNeuronPlanLab

from triade.core.runner import TriadeRunner
from triade.db import connection_metrics, sqlite3


class Host:
    foreground = False

    def allowed(self):
        return True

    def foregroundPending(self):
        return self.foreground


class WorkerNeuronPlanTests(unittest.TestCase):
    def test_evidence_bound_proposal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "lab.sqlite3"
            baseline = connection_metrics()["open_connections"]

            def transport(system, prompt, limit):
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": MODEL_SHA,
                        "cpu_threads": 2,
                        "gpu_layers": 0,
                        "context": 1024,
                        "response": '{"tone":"friendly"}' if limit == 32 else "Hola",
                        "generated_tokens": 8,
                        "prompt_tokens": 100,
                    }
                )

            runner = TriadeRunner(
                runs_dir=root / "runs",
                db_path=db,
                config_path=root / "missing.yml",
                use_ollama=False,
                local_only=True,
                isolated_cycle=True,
                isolated_inference=True,
                injected_model_client=AndroidNativeProvider(transport),
                shared_model=MODEL,
            )
            try:
                result = runner.run(
                    "Hola",
                    source="synthetic_lab",
                    semantic_recall_enabled=False,
                    propose_neurons=False,
                )
                self.assertEqual(result["status"], "blocked")
            finally:
                runner.close()
            host = Host()
            reading = {
                "ramMiB": 4096,
                "diskGiB": 10,
                "thermal": 0,
                "batteryPercent": 80,
                "charging": False,
                "cpuCount": 8,
                "lowMemory": False,
                "powerSave": False,
                "ageMillis": 0,
            }
            lab = WorkerNeuronPlanLab(
                db_path=db,
                runs_dir=root / "runs",
                host=host,
                read_resources=lambda: reading.copy(),
                worker_id="proposal-lab",
            )
            with self.assertRaises(ValueError):
                lab.submit("../other")
            run_id = result["run_id"]
            self.assertEqual(direct_next(lab, [run_id, run_id])["status"], "blocked")
            self.assertEqual(
                direct_next(lab, [run_id, "../other"])["status"], "blocked"
            )
            host.foreground = True
            self.assertEqual(direct_next(lab, [run_id])["status"], "deferred")
            host.foreground = False
            task = lab.submit(result["run_id"])
            self.assertIsNone(
                lab.store.claim("normal-worker", exclude_lab_neuron_scopes=True)
            )
            self.assertIsNone(
                lab.store.claim_task(
                    task["task_id"], "normal-worker", exclude_lab_neuron_scopes=True
                )
            )
            self.assertEqual(lab.store.get(task["task_id"])["attempt"], 0)
            self.assertEqual(lab.submit(result["run_id"])["task_id"], task["task_id"])
            host.foreground = True
            self.assertEqual(lab.step(task["task_id"])["status"], "deferred")
            self.assertEqual(lab.store.get(task["task_id"])["attempt"], 0)
            host.foreground = False
            self.assertEqual(lab.step(task["task_id"])["status"], "observed")
            self.assertEqual(lab.step(task["task_id"])["status"], "already_observed")
            receipt = lab.read(task["task_id"])
            mission = direct_next(lab, [run_id])
            self.assertEqual(mission["status"], "candidate_ready")
            self.assertEqual(mission["proposal_task_id"], task["task_id"])
            self.assertEqual(mission["director"], "central")
            self.assertEqual(mission["next_stage"], "formation_review")
            self.assertFalse(mission["education_executed"])
            self.assertFalse(mission["learning_admitted"])
            self.assertFalse(mission["execution_authorized"])
            self.assertEqual(direct_next(lab, [run_id]), mission)
            print("PV30_MISSION_PASS central=true evidence=true execution=false")
            host.foreground = True
            self.assertEqual(create_candidate(lab, [run_id])["status"], "deferred")
            host.foreground = False
            created = create_candidate(lab, [run_id])
            self.assertEqual(created["status"], "candidate_created")
            self.assertFalse(created["execution_authorized"])
            self.assertEqual(created["candidate"]["status"], "awaiting_formation")
            reopened_lab = WorkerNeuronPlanLab(
                db_path=db,
                runs_dir=root / "runs",
                host=host,
                read_resources=lambda: reading.copy(),
                worker_id="creator-recovery",
            )
            self.assertEqual(read_creator_candidate(reopened_lab), created["candidate"])
            replayed = create_candidate(reopened_lab, [run_id])
            self.assertEqual(replayed["status"], "candidate_reused")
            self.assertEqual(replayed["candidate"], created["candidate"])
            host.foreground = True
            self.assertEqual(prepare_formation(lab)["status"], "deferred")
            host.foreground = False
            formed = prepare_formation(lab)
            self.assertEqual(formed["status"], "formation_created")
            contract = formed["formation"]
            self.assertEqual(contract["status"], "awaiting_education")
            self.assertEqual(
                contract["candidate_id"], created["candidate"]["candidate_id"]
            )
            self.assertEqual(len(contract["held_out_case_ids"]), 8)
            self.assertFalse(contract["competence_certified"])
            self.assertFalse(contract["learning_admitted"])
            self.assertFalse(contract["execution_authorized"])
            self.assertEqual(read_formation(reopened_lab), contract)
            self.assertEqual(
                prepare_formation(reopened_lab)["status"], "formation_reused"
            )
            self.assertEqual(receipt["proposal"]["status"], "candidate_plan")
            self.assertFalse(receipt["learning_admitted"])
            self.assertFalse(receipt["promotion_allowed"])
            self.assertIn("creator", receipt["proposal"]["central"]["route"]["steps"])
            self.assertEqual(
                len(receipt["proposal"]["curriculum"]["held_out_case_ids"]), 8
            )
            labels = iter(["NO", "SI", "NO"])
            education_calls = []

            def education_transport(system, prompt, limit):
                education_calls.append(system)
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": MODEL_SHA,
                        "cpu_threads": 2,
                        "gpu_layers": 0,
                        "context": 1024,
                        "response": next(labels),
                        "generated_tokens": 2,
                        "prompt_tokens": 100,
                    }
                )

            educator = WorkerEducationLab(
                lab, AndroidNativeProvider(education_transport)
            )
            with self.assertRaises(ValueError):
                educator.submit(task["task_id"], "echo-1", "assisted")
            before = educator.submit(task["task_id"], "echo-1", "baseline")
            self.assertIsNone(
                lab.store.claim("normal-worker", exclude_lab_neuron_scopes=True)
            )
            self.assertIsNone(
                lab.store.claim_task(
                    before["task_id"], "normal-worker", exclude_lab_neuron_scopes=True
                )
            )
            self.assertEqual(lab.store.get(before["task_id"])["attempt"], 0)
            host.foreground = True
            self.assertEqual(educator.step(before["task_id"])["status"], "deferred")
            self.assertEqual(education_calls, [])
            host.foreground = False
            self.assertEqual(educator.step(before["task_id"])["status"], "observed")
            self.assertEqual(
                educator.step(before["task_id"])["status"], "already_observed"
            )
            assisted = educator.submit(
                task["task_id"], "echo-1", "assisted", parent_id=before["task_id"]
            )
            self.assertEqual(educator.step(assisted["task_id"])["status"], "observed")
            final = educator.submit(
                task["task_id"],
                "echo-1",
                "unassisted_repeat",
                parent_id=assisted["task_id"],
            )
            self.assertEqual(educator.step(final["task_id"])["status"], "observed")
            reopened = WorkerEducationLab(
                lab, AndroidNativeProvider(education_transport)
            )
            review = reopened.review(final["task_id"])
            self.assertEqual(len(education_calls), 3)
            self.assertNotIn("Lección:", education_calls[0])
            self.assertIn("Lección:", education_calls[1])
            self.assertNotIn("Lección:", education_calls[2])
            self.assertTrue(review["assistance_improved"])
            self.assertFalse(review["unassisted_passed"])
            self.assertFalse(review["learning_demonstrated"])
            self.assertFalse(review["promotion_allowed"])
            host.foreground = True
            self.assertEqual(
                archive_education_review(reopened, final["task_id"])["status"],
                "deferred",
            )
            host.foreground = False
            archived = archive_education_review(reopened, final["task_id"])
            self.assertEqual(archived["status"], "candidate_review")
            self.assertEqual(len(set(archived["packet_ids"])), 3)
            self.assertTrue(archived["crystal"]["observation_anchors_matched"])
            self.assertFalse(archived["learning_admitted"])
            self.assertFalse(archived["central_review"]["execution_authorized"])
            self.assertEqual(
                archived["bodega_candidate"]["promotion_status"], "candidate"
            )
            self.assertFalse(archived["promotion_allowed"])
            replay = archive_education_review(reopened, final["task_id"])
            self.assertEqual(replay["packet_ids"], archived["packet_ids"])
            self.assertEqual(len(education_calls), 3)
            with sqlite3.connect(db) as conn:
                count = conn.execute(
                    "SELECT COUNT(*) FROM experience_packet_archive"
                ).fetchone()[0]
                self.assertEqual(count, 3)
            partial = review_cohort(reopened, task["task_id"])
            self.assertEqual(partial["status"], "incomplete")
            self.assertEqual(len(partial["missing_case_ids"]), 7)
            self.assertIsNone(partial["scores"]["baseline"]["accuracy"])
            self.assertFalse(partial["rubric_passed"])
            preview = interpret_education(reopened)
            self.assertEqual(preview["status"], "incomplete")
            self.assertEqual(len(preview["missing_case_ids"]), 7)
            self.assertEqual(fuse_experiences(reopened)["status"], "incomplete")
            self.assertEqual(
                consolidate_cohort(reopened, task["task_id"])["status"], "incomplete"
            )

            # Seven additional cases: one regression and one unscorable phase.
            # The fixture labels are fixed, not supplied by the evaluator.
            cohort_labels = iter(
                [
                    "SI",
                    "SI",
                    "NO",
                    "NO",
                    "NO",
                    "NO",
                    "NO",
                    "NO",
                    "NO",
                    "SI",
                    "SI",
                    "SI",
                    "NO",
                    "NO",
                    "NO",
                    "SI",
                    "SI",
                    "SI",
                    "invalid",
                    "NO",
                    "NO",
                ]
            )
            cohort_calls = []

            def cohort_transport(system, prompt, limit):
                cohort_calls.append(limit)
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": MODEL_SHA,
                        "cpu_threads": 2,
                        "gpu_layers": 0,
                        "context": 1024,
                        "response": next(cohort_labels),
                        "generated_tokens": 2,
                        "prompt_tokens": 100,
                    }
                )

            cohort = WorkerEducationLab(lab, AndroidNativeProvider(cohort_transport))
            host.foreground = True
            self.assertEqual(advance_education(cohort)["status"], "deferred")
            self.assertEqual(cohort_calls, [])
            host.foreground = False
            for index in range(2, 9):
                for phase in ("baseline", "assisted", "unassisted_repeat"):
                    item = advance_education(cohort)
                    self.assertEqual(item["status"], "observed")
                    self.assertEqual(item["case_id"], f"echo-{index}")
                    self.assertEqual(item["phase"], phase)
                    self.assertEqual(item["candidate_id"], contract["candidate_id"])
            completed = advance_education(cohort)
            self.assertEqual(completed["status"], "awaiting_independent_verification")
            self.assertFalse(completed["learning_demonstrated"])
            self.assertEqual(len(cohort_calls), 21)
            self.assertEqual(advance_education(cohort), completed)
            self.assertEqual(len(cohort_calls), 21)
            print("PV30_EDUCATOR_PASS phases=24 resume=true learned=false")
            aggregate = review_cohort(cohort, task["task_id"])
            self.assertEqual(aggregate["status"], "complete")
            self.assertEqual(aggregate["scores"]["baseline"]["correct"], 6)
            self.assertEqual(aggregate["scores"]["assisted"]["correct"], 8)
            self.assertEqual(aggregate["scores"]["unassisted_repeat"]["correct"], 6)
            self.assertEqual(aggregate["scores"]["baseline"]["unscorable"], 1)
            self.assertEqual(aggregate["regression_ids"], ["echo-2"])
            self.assertEqual(aggregate["transient_assistance_ids"], ["echo-1"])
            self.assertFalse(aggregate["rubric_passed"])
            self.assertFalse(aggregate["learning_demonstrated"])
            self.assertEqual(review_cohort(cohort, task["task_id"]), aggregate)
            host.foreground = True
            self.assertEqual(interpret_education(cohort)["status"], "deferred")
            host.foreground = False
            qualia = interpret_education(cohort)
            self.assertEqual(qualia["status"], "hypothesis_ready")
            self.assertEqual(
                qualia["observation"]["needs"],
                [
                    "investigate_unscorable_measurements",
                    "investigate_regressions",
                    "investigate_assistance_dependency",
                    "refine_curriculum",
                ],
            )
            self.assertEqual(qualia["central_review"]["status"], "hypothesis")
            self.assertEqual(qualia["storage_status"], "candidate")
            self.assertFalse(qualia["learning_admitted"])
            self.assertFalse(qualia["state_written"])
            self.assertEqual(interpret_education(cohort), qualia)
            self.assertEqual(len(cohort_calls), 21)
            print("PV30_QUALIA_PASS needs=true evidence=true learned=false")
            self.assertEqual(len(cohort_calls), 21)
            host.foreground = True
            self.assertEqual(
                consolidate_cohort(cohort, task["task_id"])["status"], "deferred"
            )
            host.foreground = False
            candidate = consolidate_cohort(cohort, task["task_id"])
            self.assertEqual(candidate["status"], "candidate_recorded")
            self.assertEqual(candidate["disposition"], "continue_investigation")
            self.assertEqual(len(candidate["chains"]), 8)
            packet_ids = {
                pid for chain in candidate["chains"] for pid in chain["packet_ids"]
            }
            self.assertEqual(len(packet_ids), 24)
            self.assertFalse(candidate["hypothalamus_feedback"]["state_written"])
            self.assertFalse(candidate["learning_admitted"])
            stored = read_candidate(db, task["task_id"])
            self.assertEqual(stored["review"], aggregate)
            self.assertEqual(consolidate_cohort(cohort, task["task_id"]), candidate)
            host.foreground = True
            self.assertEqual(fuse_experiences(cohort)["status"], "deferred")
            host.foreground = False
            fusion = fuse_experiences(cohort)
            self.assertEqual(fusion["status"], "candidate_fused")
            self.assertEqual(fusion["packet_count"], 24)
            self.assertEqual(len(fusion["chains"]), 8)
            self.assertEqual(fusion["regression_ids"], ["echo-2"])
            self.assertEqual(fusion["transient_assistance_ids"], ["echo-1"])
            self.assertEqual(fusion["disposition"], "continue_investigation")
            self.assertFalse(fusion["stable_memory_written"])
            self.assertFalse(fusion["learning_admitted"])
            self.assertEqual(fuse_experiences(cohort), fusion)
            print("PV30_CRYSTAL_PASS chains=8 packets=24 learned=false")
            host.foreground = True
            self.assertEqual(store_experience(cohort)["status"], "deferred")
            host.foreground = False
            memory = store_experience(cohort)
            self.assertEqual(memory["status"], "candidate_stored")
            self.assertEqual(memory["memory"]["fusion"], fusion)
            self.assertEqual(read_memory(reopened_lab), memory["memory"])
            self.assertEqual(
                find_need(reopened_lab, "investigate_regressions"),
                [memory["memory"]],
            )
            self.assertEqual(find_need(reopened_lab, "unknown_need"), [])
            replay_memory = store_experience(cohort)
            self.assertEqual(replay_memory["status"], "candidate_reused")
            self.assertEqual(replay_memory["memory"], memory["memory"])
            with sqlite3.connect(db) as conn:
                count = conn.execute(
                    "SELECT COUNT(*) FROM pv30_bodega_needs"
                ).fetchone()[0]
                self.assertEqual(count, 4)
                conn.execute(
                    "DELETE FROM pv30_bodega_needs WHERE need=?",
                    ("investigate_regressions",),
                )
            with self.assertRaises(ValueError):
                read_memory(reopened_lab)
            with self.assertRaises(ValueError):
                store_experience(cohort)
            print("PV30_BODEGA_PASS persistent=true indexed=true learned=false")
            self.assertEqual(len(cohort_calls), 21)
            with sqlite3.connect(db) as conn:
                count = conn.execute(
                    "SELECT COUNT(*) FROM experience_packet_archive"
                ).fetchone()[0]
                self.assertEqual(count, 24)
                conn.execute(
                    "UPDATE synthetic_education_candidates SET record_json='{}'"
                )
            with self.assertRaises(ValueError):
                read_candidate(db, task["task_id"])
            with self.assertRaises(ValueError):
                fuse_experiences(cohort)

            with sqlite3.connect(db) as conn:
                for table in ("neurons", "learning_queue", "semantic_documents"):
                    count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    self.assertEqual(count, 0, table)
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            with sqlite3.connect(db) as conn:
                conn.execute("UPDATE pv30_formation_contracts SET record_json='{}'")
            with self.assertRaises(ValueError):
                read_formation(reopened_lab)
            with self.assertRaises(ValueError):
                prepare_formation(reopened_lab)
            print("PV30_FORMATION_PASS persistent=true curriculum=true learned=false")
            with sqlite3.connect(db) as conn:
                self.assertEqual(
                    conn.execute(
                        "SELECT COUNT(*) FROM pv30_creator_candidates"
                    ).fetchone()[0],
                    1,
                )
                conn.execute("UPDATE pv30_creator_candidates SET record_json='{}'")
            with self.assertRaises(ValueError):
                read_creator_candidate(reopened_lab)
            with self.assertRaises(ValueError):
                create_candidate(reopened_lab, [run_id])
            print("PV30_CREATOR_PASS persistent=true reuse=true activation=false")
            with self.assertRaises(ValueError):
                advance_education(cohort)
            with self.assertRaises(ValueError):
                interpret_education(cohort)
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print(
                "PV27_WORKER_NEURON_PLAN_PASS evidence=true learning=false full=false"
            )
            print("PV27_WORKER_EDUCATION_PASS phases=3 assistance=true learned=false")
            print("PV27_WORKER_EXPERIENCE_PASS packets=3 replay=true learned=false")
            print("PV27_EDUCATION_COHORT_PASS cases=8 phases=24 learned=false")
            print(
                "PV27_EDUCATION_CANDIDATE_PASS packets=24 feedback=true learned=false"
            )

    def test_integrated_cycle_from_fresh_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "lab.sqlite3"
            baseline = connection_metrics()["open_connections"]

            def transport(system, prompt, limit):
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": MODEL_SHA,
                        "cpu_threads": 2,
                        "gpu_layers": 0,
                        "context": 1024,
                        "response": '{"tone":"friendly"}' if limit == 32 else "Hola",
                        "generated_tokens": 8,
                        "prompt_tokens": 100,
                    }
                )

            runner = TriadeRunner(
                runs_dir=root / "runs",
                db_path=db,
                config_path=root / "missing.yml",
                use_ollama=False,
                local_only=True,
                isolated_cycle=True,
                isolated_inference=True,
                injected_model_client=AndroidNativeProvider(transport),
                shared_model=MODEL,
            )
            try:
                result = runner.run(
                    "Hola",
                    source="synthetic_lab",
                    semantic_recall_enabled=False,
                    propose_neurons=False,
                )
                self.assertEqual(result["status"], "blocked")
            finally:
                runner.close()
            host = Host()
            reading = {
                "ramMiB": 4096,
                "diskGiB": 10,
                "thermal": 0,
                "batteryPercent": 80,
                "charging": False,
                "cpuCount": 8,
                "lowMemory": False,
                "powerSave": False,
                "ageMillis": 0,
            }
            lab = WorkerNeuronPlanLab(
                db_path=db,
                runs_dir=root / "runs",
                host=host,
                read_resources=lambda: reading.copy(),
                worker_id="proposal-lab",
            )
            run_id = result["run_id"]
            calls = []

            def education_transport(system, prompt, limit):
                calls.append(limit)
                return json.dumps(
                    {
                        "status": "PASS",
                        "model_sha256": MODEL_SHA,
                        "cpu_threads": 2,
                        "gpu_layers": 0,
                        "context": 1024,
                        "response": "NO",
                        "generated_tokens": 2,
                        "prompt_tokens": 100,
                    }
                )

            educator = WorkerEducationLab(
                lab, AndroidNativeProvider(education_transport)
            )
            now = [0.0]
            turn = ResidentCycleTurn(educator, run_id, clock=lambda: now[0])
            host.foreground = True
            self.assertEqual(turn.step()["status"], "deferred")
            host.foreground = False
            reading["thermal"] = 3
            self.assertEqual(turn.step()["status"], "deferred")
            reading["thermal"] = 0
            self.assertEqual(turn.step()["status"], "candidate_created")
            self.assertEqual(turn.step()["status"], "idle")
            self.assertEqual(turn.worker_turn()["status"], "formation_created")
            now[0] += 60
            for index in range(24):
                now[0] += 60
                if index == 9:
                    lab = WorkerNeuronPlanLab(
                        db_path=db,
                        runs_dir=root / "runs",
                        host=host,
                        read_resources=lambda: reading.copy(),
                        worker_id="cycle-recovery",
                    )
                    educator = WorkerEducationLab(
                        lab, AndroidNativeProvider(education_transport)
                    )
                    turn = ResidentCycleTurn(educator, run_id, clock=lambda: now[0])
                reading["ageMillis"] = 6000
                self.assertEqual(turn.step()["status"], "deferred")
                self.assertEqual(len(calls), index)
                reading["ageMillis"] = 0
                item = turn.step()
                self.assertEqual(item["status"], "observed")
                self.assertFalse(item["native_execution_attested"])
                self.assertEqual(len(calls), index + 1)
                self.assertEqual(turn.step()["status"], "idle")
            now[0] += 60
            self.assertEqual(turn.step()["status"], "candidate_stored")
            now[0] += 60
            final = turn.step()["cycle"]
            self.assertEqual(final["status"], "cycle_candidate_complete")
            self.assertEqual(final["packet_count"], 24)
            self.assertIn("refine_curriculum", final["next_mission_candidates"])
            self.assertFalse(final["learning_admitted"])
            self.assertEqual(advance_cycle(educator, run_id), final)
            self.assertEqual(len(calls), 24)
            self.assertEqual(advance_cycle(educator, "../other")["status"], "blocked")
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM neurons").fetchone()[0], 0
                )
                conn.execute("DELETE FROM pv30_bodega_needs")
            with self.assertRaises(ValueError):
                advance_cycle(educator, run_id)
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV30_CYCLE_PASS phases=24 resume=true feedback=true learned=false")
            print("PV31_RESIDENT_PASS scheduled=true deferred=true native=false")

    def test_worker_scope_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            from triade.runtime.task_leases import AutonomousTaskStore

            store = AutonomousTaskStore(Path(tmp) / "scope.sqlite3")
            for index, scope in enumerate(
                ("synthetic_neuron_plan", "synthetic_worker_education")
            ):
                store.enqueue(
                    "neuron_education_cycle",
                    {"scope": scope},
                    idempotency_key=f"lab:{index}",
                    priority=0,
                )
            normal = store.enqueue(
                "neuron_education_cycle", {}, idempotency_key="normal"
            )
            claimed = store.claim("normal-worker", exclude_lab_neuron_scopes=True)
            self.assertEqual(claimed["task_id"], normal["task_id"])
            self.assertIsNone(
                store.claim("normal-worker", exclude_lab_neuron_scopes=True)
            )
            print("PV31_WORKER_SCOPE_PASS lab_isolated=true normal_claim=true")
