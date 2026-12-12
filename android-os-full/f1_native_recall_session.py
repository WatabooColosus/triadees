"""Native CI-only memory recall using canonical Bodega and Central review."""

import json

from f1_education_bodega_probe import SCOPE, exercise
from f1_education_central_recall import step
from f1_education_recall_review import manifest
from f1_native_cohort_session import CohortSession
from f1_recall_source import NATIVE
from f1_remediation_source import SOURCE


class RecallSession(CohortSession):
    def __init__(self, cache, now_ms):
        plan = manifest(SOURCE)
        if len(plan["steps"]) != 16:
            raise ValueError("unexpected recall size")
        super().__init__(cache, now_ms)
        try:
            self.db = self.root / "education.sqlite3"
            report = exercise(self.db, SOURCE, NATIVE)
            self.anchor = report["anchor"]
            self.storage_id = report["candidate_recovered"]["storage_id"]
            if self.manifest["rule"] != plan["rule"]:
                raise ValueError("recall rule mismatch")
            self.manifest = plan
        except BaseException:
            self.close()
            raise

    def provenance_json(self):
        return json.dumps(
            {
                "storage_id": self.storage_id,
                "source_sha256": self.anchor["source_evidence_sha256"],
                "packet_id": self.anchor["packet_id"],
            },
            sort_keys=True,
        )

    def _capture(self, host):
        return step(
            self.db,
            self.anchor,
            SOURCE,
            NATIVE,
            host,
            self.owner,
            self.index,
            scope=SCOPE,
        )
