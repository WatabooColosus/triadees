"""Host fixtures verify the authority contract, not physical inference."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pv29_metabolic_owner import MetabolicOwner
from pv31_independent_review import digest, verify
from pv31_integral_review import review as integral_review
from pv31_native_capture import Capture
from pv31_native_curriculum import STEPS, step
from pv31_native_education import probe
from pv31_native_transfer import step_json
from pv32_adaptive_formation import prepare
from pv32_candidate_memory import find, store
from pv32_candidate_memory import recover as recover_memory
from pv32_central_mission import direct
from pv32_ontology_capability import build, query
from pv32_qualia_needs import interpret
from pv32_recoverable_procedure import apply, compile_procedure, recover, serialize
from pv32_retention import measure
from pv32_retention import verify as verify_retention
from pv32_specialized_creator import evaluate_case, propose
from pv33_activity_gate import assess
from pv33_capability_route import route
from pv33_resident_education_turn import ResidentEducationTurn
from pv34_curriculum_recovery import ACKNOWLEDGMENT, resolve
from pv34_education_readiness import observe as observe_readiness
from pv35_resident_central import direct as direct_resident
from pv35_resident_creator import review as review_creator
from pv35_resident_crystal import consolidate, restore
from pv35_resident_formation import compare
from pv35_resident_qualia import observe as observe_qualia
from pv36_resident_dispatch import dispatch
from pv37_candidate_admission import admit
from pv37_resident_review import reconstruct
from pv37_resident_transfer import acquire
from pv48_prospective_review import compare as compare_prospective
from triade.models.android_native_provider import MODEL_SHA

from triade.db import sqlite3


class Host:
    def __init__(self, path):
        self.path = path
        self.permit = False
        self.foreground = False
        self.present = False
        self.revoke = False
        self.calls = 0
        self.now = 1000

    def allowed(self):
        return self.permit

    def foregroundPending(self):
        return self.foreground

    def modelPresent(self):
        return self.present

    def getCalls(self):
        return self.calls

    def elapsedMillis(self):
        return self.now

    def restLedgerPath(self):
        return str(self.path)

    def readResources(self):
        return json.dumps(
            {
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
        )

    def generate(self, system, prompt, limit):
        self.calls += 1
        if limit != 8:
            raise AssertionError("education budget changed")
        if self.revoke:
            self.permit = False
        return json.dumps(
            {
                "status": "PASS",
                "model_sha256": MODEL_SHA,
                "cpu_threads": 2,
                "gpu_layers": 0,
                "context": 1024,
                "response": "NO",
                "generated_tokens": 1,
                "prompt_tokens": 100,
            }
        )


class NativeEducationAuthorityTest(unittest.TestCase):
    def test_pv57_capture_preserves_backend_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = Host(Path(tmp) / "rest.json")
            raw = json.loads(host.generate("system", "prompt", 8))
            raw.update(execution_backend="htp", offload_observed=True)
            with patch.object(host, "generate", return_value=json.dumps(raw)):
                capture = Capture(host)
                capture.generate("system", "prompt", 8)
                self.assertEqual(capture.call["execution_backend"], "htp")
                self.assertIs(capture.call["offload_observed"], True)

    def test_denial_and_shared_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rest.json"
            host = Host(path)
            self.assertEqual(json.loads(probe(host))["reason"], "authority")
            host.permit = True
            self.assertEqual(json.loads(probe(host))["reason"], "model_missing")
            host.present = True
            host.foreground = True
            self.assertEqual(json.loads(probe(host))["reason"], "authority")
            self.assertEqual(host.calls, 0)
            self.assertFalse(path.exists())
            host.foreground = False
            owner = MetabolicOwner(path, 1000)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    result = json.loads(probe(host))
                    self.assertEqual(result["status"], "MEASURED")
                    self.assertEqual(result["transport_calls"], 1)
                    self.assertFalse(result["native_execution_attested"])
                    self.assertEqual(result["recovery"]["status"], "REST")
                    again = json.loads(probe(host))
                    self.assertEqual(again["reason"], "shared_metabolic_recovery")
                    self.assertEqual(host.calls, 1)
            finally:
                owner.close()

    def test_resident_education_at_mobile_floor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rest.json"
            host = Host(path)
            host.permit = host.present = True
            reading = json.loads(host.readResources())
            owner = MetabolicOwner(path, 1000)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    with patch.object(
                        host,
                        "readResources",
                        return_value=json.dumps({**reading, "ramMiB": 2047}),
                    ):
                        self.assertEqual(
                            json.loads(probe(host))["reason"],
                            "education_resource_floor",
                        )
                    with patch.object(
                        host,
                        "readResources",
                        return_value=json.dumps({**reading, "ramMiB": 2048}),
                    ):
                        self.assertEqual(json.loads(probe(host))["status"], "MEASURED")
                    self.assertEqual(host.calls, 1)
            finally:
                owner.close()

    def test_revocation_discards(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rest.json"
            host = Host(path)
            host.permit = host.present = host.revoke = True
            owner = MetabolicOwner(path, 1000)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    result = json.loads(probe(host))
                    self.assertEqual(result["status"], "NOT_VERIFIED")
                    self.assertIsNone(result["report"])
                    self.assertEqual(host.calls, 1)
                    self.assertEqual(result["recovery"]["status"], "REST")
            finally:
                owner.close()
        print("PV31_NATIVE_EDUCATION_PASS revoked=true rest=true fixture=true")

    def test_full_curriculum_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            host = Host(root / "rest.json")
            host.present = host.permit = True
            owner = MetabolicOwner(host.path, host.now)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    for index, (case_id, phase) in enumerate(STEPS):
                        result = step(root, host)
                        self.assertEqual(result["status"], "MEASURED")
                        self.assertEqual(result["completed"], index + 1)
                        self.assertEqual(result["report"]["case_id"], case_id)
                        self.assertEqual(result["report"]["phase"], phase)
                        self.assertEqual(host.calls, index + 1)
                        if index + 1 < len(STEPS):
                            for _ in range(3):
                                host.now += 5000
                                deferred = step(root, host)
                                self.assertEqual(deferred["status"], "DEFERRED")
                                self.assertEqual(host.calls, index + 1)
                            host.now += 5000
                    complete = step(root, host)
                    self.assertEqual(complete["status"], "COMPLETE")
                    self.assertEqual(len(complete["receipts"]), 24)
                    self.assertEqual(step(root, host), complete)
                    self.assertEqual(host.calls, 24)
                    self.assertFalse(complete["learning_admitted"])
                    evidence = {
                        **complete,
                        "scope_released": True,
                        "physical_device_verified": False,
                        "native_calls": [
                            {
                                "index": index,
                                "receipt_sha256": digest(receipt),
                                "native_call": {
                                    "role": "educator",
                                    "status": "PASS",
                                    "model_sha256": MODEL_SHA,
                                    "synthetic_answer": "NO",
                                    "cpu_threads": 2,
                                    "gpu_layers": 0,
                                    "context": 1024,
                                    "generated_tokens": 1,
                                    "prompt_tokens": 100,
                                },
                            }
                            for index, receipt in enumerate(complete["receipts"])
                        ],
                    }
                    review = verify(evidence)
                    self.assertEqual(review["scores"]["baseline"]["correct"], 4)
                    self.assertFalse(review["rubric_passed"])
                    self.assertFalse(review["learning_demonstrated"])
                    self.assertEqual(review["model_calls"], 0)
                    transfer = {
                        "scope": "pv31_native_transfer_instrumentation",
                        "completed": 12,
                        "scope_released": True,
                        "physical_device_verified": False,
                        "production": False,
                        "learning_admitted": False,
                        "records": [],
                    }
                    for index in range(12):
                        for _ in range(4):
                            host.now += 5000
                            receipt = json.loads(step_json(host, index))
                        self.assertEqual(receipt["status"], "MEASURED")
                        transfer["records"].append(
                            {
                                "receipt": receipt,
                                "native_call": {
                                    **evidence["native_calls"][0]["native_call"]
                                },
                            }
                        )
                    # Transfer acquisition uses the same fixed cases, but must
                    # preserve its own durable intent and real captured transport.
                    transfer_host = Host(root / "transfer-rest.json")
                    transfer_host.permit = transfer_host.present = True
                    transfer_owner = MetabolicOwner(
                        transfer_host.path, transfer_host.now
                    )
                    try:
                        with patch(
                            "pv31_native_education.open_owner",
                            return_value=transfer_owner,
                        ):
                            acquired = dispatch(
                                root, transfer_host, source_commit="a" * 40
                            )
                            self.assertEqual(acquired["status"], "MEASURED", acquired)
                            self.assertEqual(acquired["transfer"]["completed"], 1)
                            self.assertEqual(acquired["model_calls"], 1)
                            self.assertEqual(transfer_host.calls, 1)
                            interrupted = root / "interrupted-transfer"
                            interrupted.mkdir()
                            shutil.copyfile(
                                root / "native-curriculum.sqlite3",
                                interrupted / "native-curriculum.sqlite3",
                            )
                            with patch(
                                "pv37_resident_transfer.step_json",
                                side_effect=RuntimeError("interrupted"),
                            ):
                                uncertain = acquire(interrupted, transfer_host)
                            self.assertEqual(uncertain["status"], "NOT_VERIFIED")
                            self.assertEqual(
                                acquire(interrupted, transfer_host)["status"], "BLOCKED"
                            )
                            self.assertEqual(transfer_host.calls, 1)
                            for index in range(1, 12):
                                for _ in range(3):
                                    transfer_host.now += 5000
                                    deferred = acquire(root, transfer_host)
                                    self.assertEqual(deferred["status"], "DEFERRED")
                                transfer_host.now += 5000
                                item = acquire(root, transfer_host)
                                self.assertEqual(item["status"], "MEASURED", item)
                                self.assertEqual(item["completed"], index + 1)
                            rebuilt = reconstruct(root, transfer_host, "a" * 40)
                            self.assertEqual(rebuilt["curriculum"], evidence)
                            self.assertEqual(
                                rebuilt["review"]["measurements_reviewed"], 36
                            )
                            self.assertEqual(rebuilt["model_calls"], 0)
                            self.assertEqual(transfer_host.calls, 12)
                            with self.assertRaises(ValueError):
                                reconstruct(interrupted, transfer_host, "a" * 40)
                            print("PV37_RECONSTRUCTION_PASS records=36 model_calls=0")
                            admission_root = root / "resident-admission"
                            admission_root.mkdir()
                            shutil.copyfile(
                                root / "native-curriculum.sqlite3",
                                admission_root / "native-curriculum.sqlite3",
                            )
                            self.assertEqual(
                                admit(interrupted, transfer_host, "a" * 40)["status"],
                                "DEFERRED",
                            )
                            dispatched_admission = dispatch(
                                admission_root, transfer_host, source_commit="a" * 40
                            )
                            admitted = dispatched_admission["candidate_admission"]
                            self.assertEqual(
                                admitted["status"], "candidate_stored", admitted
                            )
                            reused_admission = admit(
                                admission_root, transfer_host, "a" * 40
                            )
                            self.assertEqual(
                                reused_admission["status"], "candidate_reused"
                            )
                            self.assertEqual(
                                admitted["candidate_id"],
                                reused_admission["candidate_id"],
                            )
                            self.assertFalse(admitted["learning_admitted"])
                            self.assertFalse(admitted["execution_authorized"])
                            transfer_host.foreground = True
                            self.assertEqual(
                                admit(admission_root, transfer_host, "a" * 40)[
                                    "status"
                                ],
                                "DEFERRED",
                            )
                            transfer_host.foreground = False
                            self.assertEqual(transfer_host.calls, 12)
                            observed = dispatch(
                                admission_root, transfer_host, source_commit="a" * 40
                            )
                            self.assertEqual(observed["status"], "OBSERVED", observed)
                            self.assertEqual(observed["model_calls"], 0)
                            self.assertTrue(observed["feedback"]["crystal_sha256"])
                            print(
                                "PV37_PULSE_PASS transfer=true admission=true calls=0"
                            )
                            print("PV37_ADMISSION_PASS candidate=true execution=false")
                    finally:
                        transfer_owner.close()
                    print("PV37_TRANSFER_PASS durable=true replay_denied=true")
                    for change in (
                        {"gpu_layers": False},
                        {"cpu_threads": 2.0},
                        {"context": 1024.0},
                        {"execution_backend": "htp"},
                        {"offload_observed": True},
                    ):
                        with self.subTest(change=change):
                            bad = json.loads(json.dumps(evidence))
                            bad["native_calls"][0]["native_call"].update(change)
                            with self.assertRaises(ValueError):
                                verify(bad)
                            bad_transfer = json.loads(json.dumps(transfer))
                            bad_transfer["records"][0]["native_call"].update(change)
                            with self.assertRaises(ValueError):
                                integral_review(evidence, bad_transfer, "a" * 40)
                    closure = integral_review(evidence, transfer, "a" * 40)
                    self.assertEqual(host.calls, 36)
                    self.assertEqual(closure["measurements_reviewed"], 36)
                    self.assertEqual(closure["transfer_accuracy"], 0.5)
                    self.assertFalse(closure["rubrics_passed"])
                    self.assertFalse(closure["learning_admitted"])
                    self.assertIn("refine_curriculum", closure["proposed_needs"])
                    self.assertIn(
                        "investigate_transfer_errors", closure["proposed_needs"]
                    )
                    self.assertEqual(closure["model_calls"], 0)
                    needs = interpret(evidence, transfer, "a" * 40)
                    self.assertEqual(needs, interpret(evidence, transfer, "a" * 40))
                    self.assertEqual(needs["status"], "hypothesis_ready")
                    self.assertEqual(needs["observation"]["unassisted_delta"], 0)
                    self.assertIn(
                        "investigate_absent_unassisted_gain",
                        needs["observation"]["needs"],
                    )
                    self.assertFalse(needs["state_written"])
                    self.assertFalse(needs["learning_admitted"])
                    self.assertEqual(needs["model_calls"], 0)
                    self.assertEqual(host.calls, 36)
                    print(
                        "PV32_QUALIA_NEEDS_PASS deterministic=true candidate_only=true"
                    )
                    mission = direct(evidence, transfer, "a" * 40)
                    self.assertEqual(mission, direct(evidence, transfer, "a" * 40))
                    self.assertEqual(
                        mission["selected_mission"]["need"],
                        "investigate_absent_unassisted_gain",
                    )
                    self.assertEqual(mission["selected_mission"]["owner"], "trainer")
                    self.assertEqual(
                        mission["selected_mission"]["acceptance"]["regressions_max"], 0
                    )
                    self.assertFalse(mission["execution_authorized"])
                    self.assertFalse(mission["learning_admitted"])
                    self.assertEqual(host.calls, 36)
                    print(
                        "PV32_CENTRAL_MISSION_PASS deterministic=true execution=false"
                    )
                    formation = prepare(evidence, transfer, "a" * 40)
                    self.assertEqual(formation, prepare(evidence, transfer, "a" * 40))
                    self.assertEqual(formation["status"], "candidate_methods_ready")
                    self.assertEqual(len(formation["methods"]), 3)
                    self.assertFalse(formation["comparison"]["winner_selected"])
                    self.assertTrue(
                        formation["comparison"]["common_fresh_cases_required"]
                    )
                    self.assertFalse(formation["execution_authorized"])
                    self.assertFalse(formation["learning_admitted"])
                    self.assertEqual(host.calls, 36)
                    print("PV32_FORMATION_PASS methods=3 execution=false")
                    candidate = propose(evidence, transfer, "a" * 40)
                    self.assertEqual(candidate["status"], "candidate_ready")
                    self.assertEqual(
                        candidate["creator"], "reuse_existing_implementation"
                    )
                    for question, answer, expected in (
                        ("¿Pulso activo?", "PULSO ACTIVO!", True),
                        ("Pulso activo", "Pulso no activo", False),
                        ("Código 18", "codigo 81", False),
                        ("Señal recibida", "senal recibida", True),
                    ):
                        result = evaluate_case(
                            evidence, transfer, "a" * 40, candidate, question, answer
                        )
                        self.assertIs(result["observed"], expected)
                        self.assertEqual(result["model_calls"], 0)
                        self.assertFalse(result["learning_admitted"])
                    with self.assertRaises(ValueError):
                        evaluate_case(
                            evidence,
                            transfer,
                            "a" * 40,
                            {**candidate, "production": True},
                            "a",
                            "a",
                        )
                    with self.assertRaises(ValueError):
                        evaluate_case(
                            evidence, transfer, "a" * 40, candidate, "x" * 4097, "x"
                        )
                    self.assertEqual(host.calls, 36)
                    print("PV32_CREATOR_PASS reuse=true model_calls=0 candidate=true")
                    graph = build(evidence, transfer, "a" * 40)
                    self.assertEqual(graph["status"], "candidate_graph_ready")
                    self.assertEqual(graph, build(evidence, transfer, "a" * 40))
                    self.assertEqual(len(graph["facts"]), 4)
                    self.assertEqual(graph["owner"], "hypothalamus")
                    result = query(
                        evidence, transfer, "a" * 40, graph, "execution_kind"
                    )
                    self.assertEqual(result["answer"], "no_model_required")
                    self.assertFalse(result["execution_authorized"])
                    result = query(evidence, transfer, "a" * 40, graph, "semantic")
                    self.assertEqual(result["status"], "unknown")
                    with self.assertRaises(ValueError):
                        query(
                            evidence,
                            transfer,
                            "a" * 40,
                            {**graph, "facts": []},
                            "purpose",
                        )
                    self.assertEqual(host.calls, 36)
                    print("PV32_ONTOLOGY_PASS facts=4 reuse=true candidate=true")
                    procedure = compile_procedure(evidence, transfer, "a" * 40)
                    raw = serialize(procedure)
                    self.assertEqual(
                        recover(evidence, transfer, "a" * 40, raw), procedure
                    )
                    outcome = apply(
                        evidence, transfer, "a" * 40, raw, "¡Señal!", "senal"
                    )
                    self.assertTrue(outcome["case_observation"]["observed"])
                    self.assertEqual(outcome["model_calls"], 0)
                    self.assertFalse(outcome["learning_admitted"])
                    with self.assertRaises(ValueError):
                        recover(
                            evidence,
                            transfer,
                            "a" * 40,
                            serialize({**procedure, "operations": []}),
                        )
                    self.assertEqual(host.calls, 36)
                    print("PV32_RECOVERY_PASS identity=true model_calls=0")
                    self.assertEqual(
                        review_creator(root, root, host)["reason"],
                        "independent_review_evidence_required",
                    )
                    proposed = review_creator(
                        root, root, host, evidence, transfer, "a" * 40
                    )
                    self.assertEqual(proposed["status"], "proposal_review_ready")
                    self.assertFalse(proposed["new_neuron_created"])
                    self.assertFalse((root / "pv32-candidates.sqlite3").exists())
                    without_candidate = dispatch(root, host)
                    self.assertEqual(
                        without_candidate["reason"], "candidate_evidence_required"
                    )
                    self.assertFalse(without_candidate["education_dispatched"])
                    stored = store(root, evidence, transfer, "a" * 40)
                    reused = review_creator(
                        root, root, host, evidence, transfer, "a" * 40
                    )
                    self.assertEqual(reused["status"], "candidate_reuse_ready")
                    self.assertEqual(reused["candidate_id"], stored["candidate_id"])
                    self.assertFalse(reused["registry_written"])
                    self.assertFalse(reused["execution_authorized"])
                    self.assertEqual(host.calls, 36)
                    self.assertEqual(
                        review_creator(
                            root,
                            root,
                            host,
                            {**evidence, "receipts": []},
                            transfer,
                            "a" * 40,
                        )["status"],
                        "BLOCKED",
                    )
                    print("PV35_CREATOR_RESIDENT_PASS reuse=true registry=false")
                    diagnostic = compare(root, root, host, evidence, transfer, "a" * 40)
                    self.assertEqual(diagnostic["status"], "diagnostic_ready")
                    self.assertEqual(diagnostic["historical_model_correct"], 6)
                    self.assertEqual(diagnostic["symbolic_correct"], 12)
                    self.assertEqual(diagnostic["model_calls"], 0)
                    self.assertEqual(host.calls, 36)
                    self.assertFalse(diagnostic["winner_selected"])
                    self.assertFalse(diagnostic["causal_improvement_demonstrated"])
                    self.assertEqual(
                        len(diagnostic["prospective_protocol"]["cases"]), 12
                    )
                    self.assertEqual(
                        compare(root, root, host, evidence, transfer, "a" * 40),
                        diagnostic,
                    )
                    print("PV35_FORMATION_MATCHED_PASS cases=12 causal=false")
                    host.present = False
                    specialist = dispatch(root, host)
                    self.assertEqual(specialist["status"], "OBSERVED")
                    self.assertFalse(specialist["education_dispatched"])
                    self.assertTrue(specialist["specialist"]["specialist_dispatched"])
                    self.assertEqual(specialist["specialist"]["symbolic_correct"], 12)
                    self.assertEqual(specialist["model_calls"], 0)
                    self.assertEqual(host.calls, 36)
                    host.present = True
                    feedback = specialist["feedback"]
                    self.assertEqual(
                        feedback["need"], "prospective_comparison_and_retention"
                    )
                    with patch(
                        "pv36_resident_dispatch.specialize",
                        side_effect=AssertionError("duplicate diagnostic"),
                    ):
                        cached = dispatch(root, host, feedback)
                        self.assertTrue(cached["diagnostic_reused"])
                        self.assertEqual(cached["reason"], "feedback_waiting_review")
                        self.assertEqual(cached["feedback"], feedback)
                    self.assertFalse(feedback["execution_authorized"])
                    self.assertEqual(host.calls, 36)
                    prospective = dispatch(root, host, feedback, prospective=True)
                    self.assertEqual(prospective["status"], "OBSERVED", prospective)
                    report = prospective["feedback"]["prospective"]
                    self.assertEqual(report["candidate_correct"], 16)
                    self.assertEqual(report["reference_correct"], 8)
                    self.assertFalse(report["model_baseline_measured"])
                    self.assertFalse(report["promotion_allowed"])
                    with patch(
                        "pv48_prospective_review.review",
                        side_effect=AssertionError("duplicate measurement"),
                    ):
                        reused = dispatch(
                            root, host, prospective["feedback"], prospective=True
                        )
                    self.assertTrue(reused["diagnostic_reused"])
                    self.assertEqual(reused["feedback"]["prospective"], report)
                    host.permit = False
                    self.assertEqual(
                        dispatch(root, host, feedback, prospective=True)["status"],
                        "DEFERRED",
                    )
                    host.permit = True
                    self.assertEqual(host.calls, 36)
                    print("PV63_RESIDENT_PROSPECTIVE_PASS cases=16 native_calls=0")
                    print("PV36_FEEDBACK_PASS reuse=true execution=false")
                    print("PV36_SPECIALISTS_PASS candidate=true native_calls=0")
                    linked = consolidate(root, root, host, stored["candidate_id"])
                    self.assertEqual(linked["status"], "candidate_reused")
                    self.assertEqual(
                        feedback["crystal_sha256"], linked["crystal_sha256"]
                    )
                    # No prior in-memory feedback: recheck durable evidence.
                    with patch(
                        "pv35_resident_crystal.restore",
                        side_effect=AssertionError("duplicate restore"),
                    ):
                        resumed = dispatch(root, host)
                    self.assertEqual(resumed["status"], "OBSERVED")
                    self.assertEqual(
                        resumed["feedback"]["crystal_sha256"], linked["crystal_sha256"]
                    )
                    self.assertEqual(host.calls, 36)
                    print("PV36_CRYSTAL_RESIDENT_PASS durable=true model_calls=0")
                    repeated = consolidate(root, root, host, stored["candidate_id"])
                    self.assertEqual(repeated["status"], "candidate_reused")
                    restored = restore(root, root, host, stored["candidate_id"])
                    self.assertEqual(
                        restored["crystal_sha256"], linked["crystal_sha256"]
                    )
                    self.assertEqual(restored["symbolic_correct"], 12)
                    self.assertFalse(restored["stable_memory_written"])
                    self.assertEqual(host.calls, 36)
                    with self.assertRaises(ValueError):
                        restore(root, root, host, "f" * 64)
                    host.foreground = True
                    with self.assertRaises(ValueError):
                        consolidate(root, root, host, stored["candidate_id"])
                    host.foreground = False
                    print("PV35_CRYSTAL_PASS linked=true reused=true stable=false")
                    self.assertEqual(stored["status"], "candidate_stored")
                    self.assertEqual(
                        store(root, evidence, transfer, "a" * 40)["status"],
                        "candidate_reused",
                    )
                    recovered, original, novel = recover_memory(
                        root, stored["candidate_id"]
                    )
                    self.assertEqual(original, evidence)
                    self.assertEqual(novel, transfer)
                    self.assertEqual(recovered["procedure"], procedure)
                    self.assertEqual(find(root, procedure["capability"]), [recovered])
                    self.assertFalse(recovered["learning_admitted"])
                    self.assertFalse(recovered["stable_memory_written"])
                    self.assertEqual(host.calls, 36)
                    print("PV32_BODEGA_PASS indexed=true persistent=true")
                    pair = {"question": "¿Pulso listo?", "answer": "pulso listo"}
                    host.present = False
                    routed = route(
                        root, stored["candidate_id"], "response_echo", pair, host
                    )
                    self.assertEqual(routed["status"], "OBSERVED")
                    self.assertTrue(routed["observed"])
                    self.assertEqual(routed["model_calls"], 0)
                    self.assertFalse(routed["execution_authorized"])
                    self.assertFalse(routed["model_fallback"])
                    denied = route(root, "f" * 64, "response_echo", pair, host)
                    self.assertEqual(denied["status"], "BLOCKED")
                    unsupported = route(
                        root, stored["candidate_id"], "semantic", pair, host
                    )
                    self.assertEqual(unsupported["status"], "NOT_APPLICABLE")
                    host.foreground = True
                    paused = route(
                        root, stored["candidate_id"], "response_echo", pair, host
                    )
                    self.assertEqual(paused["status"], "DEFERRED")
                    self.assertIsNone(paused["observed"])
                    host.foreground = False
                    host.present = True
                    self.assertEqual(host.calls, 36)
                    print("PV33_ROUTE_PASS symbolic=true fallback=false")
                    need = recovered["needs"][0]
                    self.assertEqual(find(root, need=need), [recovered])
                    self.assertEqual(
                        find(root, procedure["capability"], need=need), [recovered]
                    )
                    self.assertEqual(find(root, need="unknown_need"), [])
                    self.assertEqual(find(root, "unknown", need=need), [])
                    with patch("pv32_candidate_memory.MAX_CANDIDATES", 1):
                        self.assertEqual(
                            store(root, evidence, transfer, "a" * 40)["status"],
                            "candidate_reused",
                        )
                        with self.assertRaises(ValueError):
                            store(root, evidence, transfer, "b" * 40)
                    print("PV33_BODEGA_PASS indexed=true bounded=true")

                    first = measure(root, stored["candidate_id"])
                    self.assertEqual(len(first["rows"]), 16)
                    self.assertEqual(first["model_calls"], 0)
                    with self.assertRaises(ValueError):
                        verify_retention(first, first)
                    second = {**first, "pid": first["pid"] + 1}
                    del second["measurement_sha256"]
                    second["measurement_sha256"] = digest(second)
                    retention = verify_retention(first, second)
                    self.assertEqual(retention["correct"], 16)
                    self.assertFalse(retention["learning_demonstrated"])
                    self.assertFalse(retention["independent_process_attested"])
                    self.assertEqual(host.calls, 36)
                    print("PV32_RETENTION_PASS cases=16 model_calls=0 fixture=true")
                    # Measure in a real second process, not a synthetic PID.
                    env = dict(os.environ)
                    env["PYTHONPATH"] = os.pathsep.join(sys.path)
                    command = [
                        sys.executable,
                        "-S",
                        "-c",
                        (
                            "import json,sys; from pv32_retention import measure; "
                            "print(json.dumps(measure(sys.argv[1], sys.argv[2])))"
                        ),
                        str(root),
                        stored["candidate_id"],
                    ]
                    second_process = json.loads(
                        subprocess.check_output(command, env=env, text=True, timeout=60)
                    )
                    self.assertNotEqual(first["pid"], second_process["pid"])
                    self.assertEqual(
                        verify_retention(first, second_process)["correct"], 16
                    )
                    comparison = compare_prospective(second_process)
                    self.assertEqual(comparison["reference_correct"], 8)
                    self.assertEqual(comparison["candidate_correct"], 16)
                    self.assertEqual(comparison["regressions"], 0)
                    self.assertFalse(comparison["model_baseline_measured"])
                    self.assertFalse(comparison["promotion_allowed"])
                    forged = {**second_process, "production": True}
                    forged.pop("measurement_sha256")
                    forged["measurement_sha256"] = digest(forged)
                    with self.assertRaises(ValueError):
                        compare_prospective(forged)
                    self.assertEqual(host.calls, 36)
                    print("PV63_PROSPECTIVE_RESTART_PASS cases=16 fixture=true")

                    transfer["records"][0]["native_call"]["synthetic_answer"] = "SI"
                    with self.assertRaises(ValueError):
                        integral_review(evidence, transfer, "a" * 40)
                    print("PV31_INTEGRAL_REVIEW_PASS phases=36 candidate_only=true")
                    evidence["native_calls"][0]["native_call"]["synthetic_answer"] = (
                        "SI"
                    )
                    with self.assertRaises(ValueError):
                        verify(evidence)
                    print(
                        "PV31_REVIEW_PASS recomputed=true tamper_denied=true fixture=true"
                    )
            finally:
                owner.close()
        print("PV31_CURRICULUM_PASS phases=24 persistent=true fixture=true")

    def test_shared_activity_advisory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            host = Host(root / "rest.json")
            host.permit = True
            self.assertEqual(assess(host, "education")["reason"], "model_missing")
            symbolic = assess(host, "symbolic")
            self.assertEqual(symbolic["status"], "REVIEW_READY")
            self.assertFalse(symbolic["execution_authorized"])
            self.assertFalse(symbolic["model_required"])
            host.present = True
            reading = json.loads(host.readResources())
            with patch.object(
                host,
                "readResources",
                return_value=json.dumps({**reading, "ramMiB": 2047}),
            ):
                self.assertEqual(assess(host, "education")["reason"], "resources")
                self.assertEqual(assess(host, "symbolic")["status"], "REVIEW_READY")
            with patch.object(
                host,
                "readResources",
                return_value=json.dumps({**reading, "ramMiB": 2048}),
            ):
                self.assertEqual(assess(host, "education")["status"], "REVIEW_READY")
            with patch.object(
                host,
                "readResources",
                return_value=json.dumps({**reading, "ageMillis": 6000}),
            ):
                self.assertEqual(assess(host, "symbolic")["status"], "PAUSED")
            owner = MetabolicOwner(host.path, host.now)
            try:
                self.assertTrue(
                    owner.reserve(
                        host.now, reading, permitted=True, foreground_pending=False
                    )
                )
                self.assertEqual(assess(host, "symbolic")["status"], "PAUSED")
                self.assertEqual(assess(host, "education")["status"], "PAUSED")
                owner.finish(host.now, successful=True)
                result = assess(host, "education")
                self.assertEqual(result["metabolic_observation"], "OBSERVE_ONLY")
                self.assertTrue(result["owner_reservation_required"])
                self.assertFalse(result["execution_authorized"])
                self.assertEqual(host.calls, 0)
            finally:
                owner.close()
        print("PV33_ACTIVITY_PASS shared=true reservation_required=true")

    def test_uncertain_curriculum_turn_is_not_replayed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            host = Host(root / "rest.json")
            host.permit = host.present = True
            owner = MetabolicOwner(host.path, host.now)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    first = step(root, host)
                    self.assertEqual(first["completed"], 1)
                    for _ in range(3):
                        host.now += 5000
                        step(root, host)
                    before = host.calls
                    with (
                        patch(
                            "pv31_native_curriculum.probe",
                            side_effect=RuntimeError("interrupted"),
                        ),
                        self.assertRaises(RuntimeError),
                    ):
                        step(root, host)
                    resumed = Host(host.path)
                    resumed.permit = resumed.present = True
                    result = step(root, resumed)
                    self.assertEqual(result["status"], "BLOCKED")
                    self.assertEqual(result["reason"], "unresolved_turn_intent")
                    self.assertGreaterEqual(result["completed"], 1)
                    self.assertEqual(resumed.calls, 0)
                    self.assertEqual(host.calls, before)
            finally:
                owner.close()
        print("PV33_RESTART_PASS durable_intent=true replay_denied=true")

    def test_governed_recovery_preserves_progress(self):
        from pv31_native_curriculum import _contract, _intent, turn_lease

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            host = Host(root / "rest.json")
            host.permit = host.present = True
            with (
                patch(
                    "pv31_native_curriculum.probe",
                    side_effect=RuntimeError("interrupted"),
                ),
                self.assertRaises(RuntimeError),
            ):
                step(root, host)
            token = _intent(0, _contract())
            self.assertEqual(
                resolve(root, host, token, ACKNOWLEDGMENT)["status"], "BLOCKED"
            )
            with patch.object(host, "recoveryAllowed", return_value=True, create=True):
                with turn_lease(root):
                    self.assertEqual(
                        resolve(root, host, token, ACKNOWLEDGMENT)["status"], "BLOCKED"
                    )
                self.assertEqual(
                    resolve(root, host, token, "automatic")["status"], "BLOCKED"
                )
                reviewed = resolve(root, host, token, ACKNOWLEDGMENT)
                self.assertEqual(reviewed["status"], "RETRY_REVIEWED")
                self.assertFalse(reviewed["prior_execution_known"])
                self.assertFalse(reviewed["execution_authorized"])
                self.assertEqual(host.calls, 0)
                with (
                    patch(
                        "pv31_native_curriculum.probe",
                        side_effect=RuntimeError("interrupted_again"),
                    ),
                    self.assertRaises(RuntimeError),
                ):
                    step(root, host)
                self.assertEqual(
                    resolve(root, host, token, ACKNOWLEDGMENT)["reason"],
                    "retry_budget_exhausted",
                )
                self.assertEqual(step(root, host)["status"], "BLOCKED")
                self.assertEqual(host.calls, 0)
        print("PV34_RECOVERY_PASS explicit=true exclusive=true retry_budget=1")

    def test_readiness_never_starts_curriculum(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            host = Host(root / "rest.json")
            host.permit = host.present = True
            target = root / "not-created"
            observed = observe_readiness(target, host)
            self.assertEqual(observed["status"], "OBSERVED")
            self.assertEqual(observed["completed"], 0)
            self.assertFalse(target.exists())
            self.assertFalse(observed["execution_authorized"])
            host.foreground = True
            self.assertEqual(observe_readiness(target, host)["status"], "PAUSED")
            self.assertEqual(host.calls, 0)
        print("PV34_READINESS_PASS read_only=true model_calls=0")

    def test_resident_qualia_observes_without_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            host = Host(root / "rest.json")
            self.assertEqual(observe_qualia(root, host)["status"], "BLOCKED")
            host.permit = host.present = True
            self.assertEqual(observe_qualia(root, host)["status"], "DEFERRED")
            owner = MetabolicOwner(host.path, host.now)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    self.assertEqual(step(root, host)["completed"], 1)
                    first = observe_qualia(root, host)
                    self.assertEqual(first["status"], "hypothesis_ready")
                    self.assertEqual(first["observation"]["completed"], 1)
                    self.assertEqual(
                        first["observation"]["needs"], ["complete_curriculum"]
                    )
                    self.assertFalse(first["learning_admitted"])
                    self.assertEqual(observe_qualia(root, host), first)
                    self.assertEqual(host.calls, 1)
                    host.foreground = True
                    self.assertEqual(observe_qualia(root, host)["status"], "BLOCKED")
            finally:
                owner.close()
        print("PV35_QUALIA_RESIDENT_PASS partial=true deterministic=true model_calls=0")

    def test_resident_central_prioritizes_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            host = Host(root / "rest.json")
            self.assertEqual(direct_resident(root, host)["status"], "BLOCKED")
            host.permit = host.present = True
            self.assertEqual(direct_resident(root, host)["status"], "DEFERRED")
            owner = MetabolicOwner(host.path, host.now)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    self.assertEqual(step(root, host)["completed"], 1)
                    first = direct_resident(root, host)
                    self.assertEqual(first["selected_mission"]["owner"], "educator")
                    self.assertEqual(direct_resident(root, host), first)
                    with (
                        patch(
                            "pv31_native_curriculum.probe",
                            side_effect=RuntimeError("interrupted"),
                        ),
                        self.assertRaises(RuntimeError),
                    ):
                        step(root, host)
                    pending = direct_resident(root, host)
                    self.assertEqual(pending["selected_mission"]["owner"], "governance")
                    self.assertTrue(pending["recovery_required"])
                    self.assertEqual(
                        pending["deferred_missions"][0]["owner"], "educator"
                    )
                    self.assertFalse(pending["execution_authorized"])
                    self.assertFalse(pending["learning_admitted"])
                    self.assertEqual(host.calls, 1)
                    host.foreground = True
                    self.assertEqual(direct_resident(root, host)["status"], "BLOCKED")
            finally:
                owner.close()
        print("PV35_CENTRAL_RESIDENT_PASS recovery_first=true execution=false")

    def test_central_dispatch_bootstrap_and_recovery_fence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            host = Host(root / "rest.json")
            self.assertFalse(dispatch(root, host)["education_dispatched"])
            host.permit = host.present = True
            owner = MetabolicOwner(host.path, host.now)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    first = dispatch(root, host)
                    self.assertEqual(first["status"], "MEASURED")
                    self.assertEqual(first["model_calls"], 1)
                    self.assertTrue(first["education_dispatched"])
                    self.assertEqual(
                        first["central_mission"]["objective"],
                        "bootstrap_fixed_curriculum",
                    )
                    with (
                        patch(
                            "pv31_native_curriculum.probe",
                            side_effect=RuntimeError("interrupted"),
                        ),
                        self.assertRaises(RuntimeError),
                    ):
                        step(root, host)
                    blocked = dispatch(root, host)
                    self.assertFalse(blocked["education_dispatched"])
                    self.assertEqual(blocked["central_mission"]["owner"], "governance")
                    self.assertEqual(blocked["model_calls"], 0)
                    self.assertEqual(host.calls, 1)
                    host.foreground = True
                    self.assertFalse(dispatch(root, host)["education_dispatched"])
            finally:
                owner.close()
        print("PV36_DISPATCH_PASS central=true recovery_fenced=true budget=1")

    def test_central_governed_recovery_without_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            host = Host(root / "rest.json")
            host.permit = host.present = True
            with (
                patch(
                    "pv31_native_curriculum.probe",
                    side_effect=RuntimeError("interrupted"),
                ),
                self.assertRaises(RuntimeError),
            ):
                step(root, host)
            self.assertEqual(dispatch(root, host)["reason"], "central_review_required")
            with patch.object(host, "recoveryAllowed", return_value=True, create=True):
                host.foreground = True
                self.assertFalse(dispatch(root, host)["education_dispatched"])
                host.foreground = False
                reviewed = dispatch(root, host)
                self.assertEqual(reviewed["status"], "RETRY_REVIEWED")
                self.assertFalse(reviewed["education_dispatched"])
                self.assertFalse(reviewed["recovery"]["prior_execution_known"])
                self.assertEqual(reviewed["model_calls"], 0)
                self.assertEqual(host.calls, 0)
                with (
                    patch(
                        "pv31_native_curriculum.probe",
                        side_effect=RuntimeError("interrupted_again"),
                    ),
                    self.assertRaises(RuntimeError),
                ):
                    step(root, host)
                exhausted = dispatch(root, host)
                self.assertEqual(exhausted["reason"], "retry_budget_exhausted")
                self.assertFalse(exhausted["education_dispatched"])
                self.assertEqual(host.calls, 0)
        print("PV46_CENTRAL_RECOVERY_PASS review_only=true retry_budget=1")

    def test_curriculum_rejects_oversized_receipt_and_database(self):
        from pv31_native_curriculum import MAX_CURRICULUM_DB_BYTES, MAX_RECEIPT_BYTES

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            host = Host(root / "rest.json")
            host.permit = host.present = True
            owner = MetabolicOwner(host.path, host.now)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    self.assertEqual(step(root, host)["completed"], 1)
                path = root / "native-curriculum.sqlite3"
                with sqlite3.connect(path) as conn:
                    conn.execute(
                        "UPDATE curriculum_receipts SET receipt=? WHERE idx=0",
                        ("x" * (MAX_RECEIPT_BYTES + 1),),
                    )
                self.assertEqual(observe_qualia(root, host)["status"], "BLOCKED")
                self.assertFalse(dispatch(root, host)["education_dispatched"])
                with path.open("r+b") as stream:
                    stream.truncate(MAX_CURRICULUM_DB_BYTES + 1)
                self.assertEqual(observe_qualia(root, host)["status"], "BLOCKED")
                self.assertEqual(host.calls, 1)
            finally:
                owner.close()
        print("PV36_RESOURCE_BOUNDS_PASS receipts=true database=true")

    def test_external_resident_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            host = Host(root / "rest.json")
            turn = ResidentEducationTurn(root)
            self.assertEqual(turn.worker_turn(host)["reason"], "authority")
            self.assertFalse((root / "native-curriculum.sqlite3").exists())
            host.permit = host.present = True
            owner = MetabolicOwner(host.path, host.now)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    first = turn.worker_turn(host)
                    self.assertEqual(first["status"], "MEASURED")
                    self.assertEqual(first["model_calls"], 1)
                    self.assertEqual(turn.worker_turn(host)["reason"], "turn_interval")
                    host.now += 5000
                    host.foreground = True
                    self.assertEqual(turn.worker_turn(host)["reason"], "authority")
                    host.foreground = False
                    resumed = ResidentEducationTurn(root)
                    result = resumed.worker_turn(host)
                    self.assertEqual(result["status"], "DEFERRED")
                    self.assertEqual(result["model_calls"], 0)
                    self.assertEqual(host.calls, 1)
                    self.assertFalse(result["learning_admitted"])
            finally:
                owner.close()
        print("PV33_RESIDENT_TURN_PASS bounded=true foreground=true rest=true")

    def test_failure_stage_does_not_authorize_transport(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = Host(Path(tmp) / "rest.json")
            host.present = host.permit = True
            with patch.object(host, "restLedgerPath", side_effect=OSError):
                result = json.loads(probe(host))
            self.assertEqual(result["status"], "NOT_VERIFIED")
            self.assertEqual(result["failure_stage"], "ledger_path")
            self.assertEqual(result["error_type"], "OSError")
            self.assertEqual(result["transport_calls"], 0)
            self.assertFalse(result["learning_admitted"])
            with patch("pv31_native_education.open_owner", side_effect=ValueError):
                result = json.loads(probe(host))
            self.assertEqual(result["failure_stage"], "ledger_open")
            self.assertEqual(result["transport_calls"], 0)
            self.assertEqual(host.calls, 0)

    def test_transfer_native_authority(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = Host(Path(tmp) / "rest.json")
            host.present = host.permit = True
            with self.assertRaises(ValueError):
                probe(host, "transfer-01", "assisted")
            with self.assertRaises(ValueError):
                step_json(host, 12)
            owner = MetabolicOwner(host.path, host.now)
            try:
                with patch("pv31_native_education.open_owner", return_value=owner):
                    result = json.loads(step_json(host, 0))
                    self.assertEqual(result["status"], "MEASURED")
                    self.assertEqual(result["report"]["case_id"], "transfer-01")
                    self.assertIsNone(result["report"]["curriculum_sha256"])
                    self.assertFalse(result["report"]["passed"])
                    self.assertEqual(host.calls, 1)
                    result = json.loads(step_json(host, 1))
                    self.assertEqual(result["reason"], "shared_metabolic_recovery")
                    self.assertEqual(host.calls, 1)
            finally:
                owner.close()
        print("PV31_TRANSFER_AUTHORITY_PASS unassisted=true rest=true fixture=true")
