"""Verify original constitution decisions with a private, owned connection."""

import tempfile
import unittest
from pathlib import Path

from triade.constitution.autonomy import (
    AutonomyClass,
    authorize,
    authorize_operation,
    authorize_task,
)
from triade.constitution.enforcer import ARTICLES, ConstitutionEnforcer
from triade.constitution.mobile_authority import review_mobile_task
from triade.constitution.safety_composition import apply_constitution_veto
from triade.core.contracts import SafetyPacket
from triade.db import connection_metrics, sqlite3


class CanonicalConstitutionTests(unittest.TestCase):
    def test_articles_and_persisted_violations(self):
        contexts = {
            1: {"modifies_identity": True},
            2: {"critical": True, "human_approved": False},
            3: {"destructive": True, "has_rollback": False},
            4: {"cross_domain_embedding": True},
            5: {"risk_level": "high", "verification_count": 1},
            6: {"is_auditable": False},
            7: {"resources_over_limit": True},
            8: {"graceful_degradation": False},
            9: {"privacy_risk": True, "user_consent": False},
            10: {"safe_improvement": False},
        }
        self.assertEqual(set(contexts), set(ARTICLES))
        baseline = connection_metrics()["open_connections"]
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "constitution.sqlite3"
            with sqlite3.connect(db) as conn:
                enforcer = ConstitutionEnforcer(conn=conn)
                check_ids = set()
                for article, context in contexts.items():
                    result = enforcer.check_article("fixture", article, context)
                    self.assertEqual(result["status"], "violation")
                    check_ids.add(result["check_id"])
                self.assertEqual(len(check_ids), 10)
                enforcer.enforce("fixture", "block", details={"synthetic": True})
            with sqlite3.connect(db) as conn:
                reopened = ConstitutionEnforcer(conn=conn)
                self.assertEqual(len(reopened.open_violations()), 10)
                self.assertEqual(reopened.doctor()["total_checks"], 10)
                self.assertEqual(reopened.doctor()["enforcement_actions"], 1)
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
        self.assertEqual(connection_metrics()["open_connections"], baseline)

    def test_autonomy_policy_is_not_native_authority(self):
        self.assertEqual(
            authorize("measure_results").autonomy_class, AutonomyClass.AUTO_SAFE
        )
        self.assertEqual(
            authorize("prepare_lesson").autonomy_class,
            AutonomyClass.AUTO_EXPERIMENTAL,
        )
        self.assertFalse(authorize("install_software").allowed)
        self.assertTrue(authorize("install_software").requires_human)
        self.assertFalse(authorize("unknown_fixture").allowed)
        self.assertFalse(
            authorize_task("unknown_fixture", {"human_approved": True}).allowed
        )
        self.assertFalse(
            authorize_operation(
                "expose_credentials",
                {"human_approved": True, "autonomy_precleared": "capability_resolver"},
            ).allowed
        )
        self.assertFalse(
            authorize_operation(
                "install_software", {"autonomy_precleared": "unknown_fixture"}
            ).allowed
        )
        print("PV27_CONSTITUTION_PASS synthetic=true runner=false production=false")

    def test_veto_never_weakens_safety(self):
        cases = (
            ("blocked", (2,), "blocked"),
            ("sandbox_only", (2,), "blocked"),
            ("approved", (2,), "requires_human_approval"),
            ("approved_with_warning", (2,), "requires_human_approval"),
            ("requires_human_approval", (2,), "requires_human_approval"),
            ("approved", (1, 2), "blocked"),
            ("approved", (3,), "blocked"),
            ("approved", (6,), "blocked"),
            ("approved", (99,), "blocked"),
            ("approved", (2, 99), "blocked"),
            ("approved", (2, 7), "blocked"),
            ("sandbox_only", (), "sandbox_only"),
            ("blocked", (), "blocked"),
        )
        for initial, articles, expected in cases:
            with self.subTest(initial=initial, articles=articles):
                packet = SafetyPacket(
                    "fixture",
                    initial,
                    "high",
                    required_controls=["existing control"],
                    human_approval_required=initial == "requires_human_approval",
                )
                apply_constitution_veto(packet, articles)
                self.assertEqual(packet.status, expected)
                self.assertEqual(
                    packet.human_approval_required,
                    expected == "requires_human_approval",
                )
                self.assertEqual(packet.required_controls, ["existing control"])
                self.assertEqual(packet.risk_level, "high")
        print("PV27_VETO_PASS cases=13 synthetic=true production=false")

    def test_connection_ownership_and_recovery(self):
        baseline = connection_metrics()["open_connections"]
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "ownership.sqlite3"
            for _ in range(16):
                with ConstitutionEnforcer(db_path=str(db)) as enforcer:
                    enforcer.check_article("fixture", 1, {"modifies_identity": True})
                enforcer.close()
                self.assertEqual(connection_metrics()["open_connections"], baseline)
            with sqlite3.connect(db) as conn:
                with ConstitutionEnforcer(conn=conn) as borrowed:
                    self.assertEqual(borrowed.doctor()["total_checks"], 16)
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(connection_metrics()["open_connections"], baseline)
        print("PV27_CONSTITUTION_LIFECYCLE_PASS cycles=16 production=false")

    def test_mobile_policy_has_no_execution_authority(self):
        class Host:
            permitted = True
            pending = False

            def allowed(self):
                return self.permitted

            def foregroundPending(self):
                return self.pending

        host = Host()
        for task in (
            "goal_install",
            "goal_safe_command",
            "neuron_autopromotion",
            "unknown_fixture",
        ):
            result = review_mobile_task(task, host)
            self.assertFalse(result["admitted"])
            self.assertFalse(result["execution_authorized"])
        self.assertFalse(review_mobile_task("pulse_check")["admitted"])
        result = review_mobile_task("pulse_check", host)
        self.assertTrue(result["admitted"])
        self.assertFalse(result["execution_authorized"])
        host.pending = True
        self.assertFalse(review_mobile_task("pulse_check", host)["admitted"])
        host.pending = False
        host.permitted = False
        self.assertFalse(review_mobile_task("pulse_check", host)["admitted"])
        self.assertFalse(review_mobile_task("pulse_check", object())["admitted"])
        print("PV27_MOBILE_POLICY_PASS fixture=true native=false production=false")
