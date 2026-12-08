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
